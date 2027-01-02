"""HD1910 tasks must use the Feetech model without changing robot conventions."""

import mujoco
import numpy as np
import pytest
from bam.model import load_model
from mjlab.tasks.registry import list_tasks, load_env_cfg, load_rl_cfg


BASE = "Mjlab-Velocity-Flat-MicroDuck"
FLAT = f"{BASE}-HD1910"
ROUGH = "Mjlab-Velocity-Rough-MicroDuck-HD1910"
JOINTS = [
    "left_hip_yaw", "left_hip_roll", "left_hip_pitch", "left_knee", "left_ankle",
    "neck_pitch", "head_pitch", "head_yaw", "head_roll",
    "right_hip_yaw", "right_hip_roll", "right_hip_pitch", "right_knee", "right_ankle",
]


@pytest.mark.parametrize("task", [FLAT, ROUGH])
def test_hd1910_registered(task):
    assert task in list_tasks()


def test_hd1910_loads_real_bam_model():
    actuator = load_env_cfg(FLAT).scene.entities["robot"].articulation.actuators[0]
    model = load_model(actuator.json_path)
    assert type(model.actuator).__name__ == "STS3215Actuator"
    assert model.kt.value == pytest.approx(0.6237611235393989)
    assert model.R.value == pytest.approx(4.910191564179625)
    assert model.armature.value == pytest.approx(0.0017819049974475338)
    assert model.load_friction_motor_quad.value > 0
    assert model.load_friction_external_stribeck.value > 0
    assert actuator.kp_fw == 5.0
    assert actuator.vin_min <= actuator.vin_range[0] <= actuator.vin_range[1]


@pytest.mark.parametrize("task", [FLAT, ROUGH])
@pytest.mark.parametrize("play", [False, True])
def test_hd1910_preserves_geometry_pose_and_policy_contract(task, play):
    cfg = load_env_cfg(task, play=play)
    base = load_env_cfg(task.removesuffix("-HD1910"), play=play)
    robot = cfg.scene.entities["robot"]
    original = base.scene.entities["robot"]
    model = robot.spec_fn().compile()
    base_model = original.spec_fn().compile()
    joint_names = [model.joint(i).name for i in range(model.njnt)
                   if model.jnt_type[i] == mujoco.mjtJoint.mjJNT_HINGE
                   and not model.joint(i).name.startswith("passive_")]
    assert joint_names == JOINTS
    assert model.nu == 14
    # Feetech build: mass+inertia scaled uniformly to the HD1910 total, CoM kept.
    from mjlab_microduck.tasks.microduck_hd1910_env_cfg import hd1910_total_mass_kg
    factor = hd1910_total_mass_kg() / base_model.body_mass.sum()
    np.testing.assert_allclose(model.body_mass, base_model.body_mass * factor, rtol=1e-9)
    np.testing.assert_allclose(model.body_inertia, base_model.body_inertia * factor, rtol=1e-6)
    np.testing.assert_allclose(model.body_ipos, base_model.body_ipos)
    assert robot.init_state == original.init_state
    assert list(cfg.observations["actor"].terms) == list(base.observations["actor"].terms)
    assert cfg.actions == base.actions
    assert cfg.decimation * cfg.sim.mujoco.timestep == pytest.approx(0.02)
    assert "expand_bam_friction_fields" in cfg.events


def test_hd1910_factories_do_not_mutate_other_tasks():
    from mjlab_microduck.tasks.microduck_hd1910_env_cfg import (
        make_microduck_hd1910_velocity_env_cfg,
    )
    from mjlab_microduck.tasks.microduck_velocity_env_cfg import (
        make_microduck_velocity_env_cfg,
    )

    first = make_microduck_hd1910_velocity_env_cfg()
    first_robot = first.scene.entities["robot"]
    first_robot.articulation.actuators[0].kp_fw = 99
    first_robot.init_state.joint_pos[".*left_hip_pitch.*"] = 1.0
    second = make_microduck_hd1910_velocity_env_cfg()
    original = make_microduck_velocity_env_cfg()
    assert second.scene.entities["robot"].articulation.actuators[0].kp_fw == 5.0
    assert second.scene.entities["robot"].init_state == original.scene.entities["robot"].init_state
    original_actuator = original.scene.entities["robot"].articulation.actuators[0]
    assert original_actuator.motor_name == "xl330"
    assert original_actuator.kp_fw == 200.0
    assert load_rl_cfg(FLAT).experiment_name != load_rl_cfg(BASE).experiment_name
    assert load_rl_cfg(FLAT).actor.obs_normalization


def test_hd1910_mass_defaults_and_env_override(monkeypatch):
    from mjlab_microduck.tasks import microduck_hd1910_env_cfg as h

    monkeypatch.delenv(h.HD1910_MASS_ENV_VAR, raising=False)
    model = h.make_microduck_hd1910_velocity_env_cfg().scene.entities["robot"].spec_fn().compile()
    assert model.body_mass.sum() == pytest.approx(h.HD1910_DEFAULT_MASS_KG)
    monkeypatch.setenv(h.HD1910_MASS_ENV_VAR, "0.85")
    model = h.make_microduck_hd1910_velocity_env_cfg().scene.entities["robot"].spec_fn().compile()
    assert model.body_mass.sum() == pytest.approx(0.85)
    monkeypatch.setenv(h.HD1910_MASS_ENV_VAR, "85")
    with pytest.raises(ValueError):
        h.make_microduck_hd1910_velocity_env_cfg()
    # The XL330 task keeps the original 737 g model.
    base = load_env_cfg(BASE).scene.entities["robot"].spec_fn().compile()
    assert base.body_mass.sum() == pytest.approx(h.XL330_MODEL_MASS_KG, abs=1e-4)


@pytest.mark.parametrize("task", [FLAT, ROUGH, "Mjlab-Balance-Flat-MicroDuck-HD1910"])
def test_hd1910_mass_dr_covers_all_bodies(task):
    import math
    from mjlab_microduck.tasks.microduck_hd1910_env_cfg import HD1910_MASS_DR_RANGE

    cfg = load_env_cfg(task)
    term = cfg.events["randomize_mass_inertia"]
    assert term.params["asset_cfg"].body_names == (".*",)
    lo, hi = (math.exp(2 * a) for a in term.params["alpha_range"])
    assert (lo, hi) == pytest.approx(HD1910_MASS_DR_RANGE)
    model = cfg.scene.entities["robot"].spec_fn().compile()
    from mjlab_microduck.tasks.microduck_hd1910_env_cfg import hd1910_total_mass_kg
    assert model.body_mass.sum() == pytest.approx(hd1910_total_mass_kg())
    base = load_env_cfg(BASE).events["randomize_mass_inertia"]
    assert base.params["asset_cfg"].body_names == ("trunk_base",)


def test_hd1910_voltage_covers_2s_battery_sag():
    actuator = load_env_cfg(FLAT).scene.entities["robot"].articulation.actuators[0]
    lo, hi = actuator.vin_range
    assert lo <= 6.5 and hi >= 8.4  # 2S Li: ~6.4 V cutoff .. 8.4 V full
    assert actuator.vin_min <= 5.0  # bench sag reached 4.6–6.5 V
    assert actuator.vin_drop_gain_range[1] > 0.2
