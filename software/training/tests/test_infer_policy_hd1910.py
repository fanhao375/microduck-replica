"""--hd1910 in scripts/infer_policy.py must rehearse the same robot the
Mjlab-*-MicroDuck-HD1910 tasks train: Feetech BAM params, kp_fw, voltage
bounds and scaled mass. The script hardcodes these (no torch import), so this
test locks them to the training cfg."""

import importlib.util
from pathlib import Path

import mujoco
import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def ip():
    spec = importlib.util.spec_from_file_location(
        "infer_policy_hd1910", REPO / "scripts" / "infer_policy.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_constants_mirror_training_cfg(ip):
    from mjlab_microduck.tasks import microduck_hd1910_env_cfg as h

    assert (REPO / ip.HD1910_M6_JSON).resolve() == h.HD1910_M6_JSON.resolve()
    assert ip.HD1910_KP_FW == h.HD1910_KP_FW
    assert ip.HD1910_VIN_RANGE == h.HD1910_VIN_RANGE
    assert ip.HD1910_VIN_DROP_GAIN_RANGE == h.HD1910_VIN_DROP_GAIN_RANGE
    assert ip.HD1910_VIN_MIN == h.HD1910_VIN_MIN
    assert ip.HD1910_DEFAULT_MASS_KG == h.HD1910_DEFAULT_MASS_KG
    assert ip.HD1910_MASS_ENV_VAR == h.HD1910_MASS_ENV_VAR


@pytest.fixture(scope="module")
def hd_sim(ip):
    bam_model = ip.load_bam_model(ip.HD1910_KP_FW, 7.4, None, json_path=str(REPO / ip.HD1910_M6_JSON))
    model, data, ctrl, names = ip.load_mujoco_with_bam(
        str(REPO / ip.MICRODUCK_XML), bam_model, 0.005, 0.2, ip.HD1910_VIN_MIN,
        force_limit_vin=max(ip.HD1910_VIN_RANGE), total_mass_kg=0.82,
    )
    return ip, bam_model, model, data, ctrl, names


def test_hd1910_model_matches_training(ip, hd_sim):
    _, bam_model, model, _, _, names = hd_sim
    assert type(bam_model.actuator).__name__ == "STS3215Actuator"
    assert len(names) == 14
    trunk = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "trunk_base")
    assert model.body_subtreemass[trunk] == pytest.approx(0.82)
    limit = max(ip.HD1910_VIN_RANGE) * bam_model.kt.value / bam_model.R.value
    assert np.allclose(model.actuator_forcerange[:, 1], limit)

    from mjlab.tasks.registry import load_env_cfg
    train = load_env_cfg("Mjlab-Velocity-Flat-MicroDuck-HD1910").scene.entities["robot"]
    train_model = train.spec_fn().compile()
    t_trunk = mujoco.mj_name2id(train_model, mujoco.mjtObj.mjOBJ_BODY, "trunk_base")
    np.testing.assert_allclose(model.body_mass[trunk:], train_model.body_mass[t_trunk:], rtol=1e-9)


def test_hd1910_holds_default_pose(hd_sim):
    ip, bam_model, model, data, ctrl, _ = hd_sim
    fj = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, "trunk_base_freejoint")
    qa = model.jnt_qposadr[fj]
    mujoco.mj_resetData(model, data)
    data.qpos[qa + 2] = 0.125
    data.qpos[qa + 3 : qa + 7] = [1, 0, 0, 0]
    jq = model.jnt_qposadr[model.actuator_trnid[:, 0]]
    data.qpos[jq] = ip.DEFAULT_POSE
    ip.reset_bam_ctrl(ctrl, data.qpos)
    np.testing.assert_allclose(bam_model.actuator.q_target_smooth, ip.DEFAULT_POSE)
    ctrl.q_target[:] = ip.DEFAULT_POSE
    mujoco.mj_forward(model, data)
    for _ in range(400):  # 2 s
        ctrl.update()
        mujoco.mj_step(model, data)
    assert not np.isnan(data.qpos).any()
    up = np.zeros(9)
    mujoco.mju_quat2Mat(up, data.qpos[qa + 3 : qa + 7])
    assert up[8] > 0.95  # trunk z-axis still near vertical: not fallen
