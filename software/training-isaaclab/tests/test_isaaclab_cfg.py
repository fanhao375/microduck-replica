"""Needs an Isaac Lab environment (skipped otherwise). No GPU or USD download needed."""

import pytest

pytest.importorskip("isaaclab_tasks.contrib.microduck.flat_env_cfg")

from isaaclab.cli import load_external_tasks  # noqa: E402
from isaaclab_tasks.utils.parse_cfg import load_cfg_from_registry  # noqa: E402

from microduck_hd1910_isaaclab import constants as c  # noqa: E402

TASKS = ["Replica-Velocity-Flat-MicroDuck-HD1910", "Replica-Velocity-Rough-MicroDuck-HD1910"]


@pytest.mark.parametrize("task", TASKS)
def test_hd1910_task_cfg(task):
    load_external_tasks()
    cfg = load_cfg_from_registry(task, "env_cfg_entry_point")
    base = load_cfg_from_registry(task.replace("Replica", "IsaacContrib").removesuffix("-HD1910"), "env_cfg_entry_point")
    for name in ("default", "backlash"):
        servo = getattr(cfg.scene.robot, name).actuators["servos"]
        assert servo.kp_fw == c.KP_FW and servo.vin_range == c.VIN_RANGE and servo.vin_min == c.VIN_MIN
        assert servo.motor.kt == c.KT and servo.motor.error_gain == pytest.approx(c.ERROR_GAIN)
        assert servo.armature == c.ARMATURE and servo.motor.max_current == 0.0
        assert (servo.backlash_joint_template is not None) == (name == "backlash")
    # Same policy interface and rewards as the official task.
    assert list(vars(cfg.observations.policy)) == list(vars(base.observations.policy))
    assert list(vars(cfg.rewards)) == list(vars(base.rewards))
    assert cfg.events.mass_inertia.params["asset_cfg"].body_names == [".*"]
    assert cfg.events.mass_inertia.params["target_mass_kg"] == c.total_mass_kg()


def test_hd1910ft_task_cfg():
    """The Feetech-fit task differs from the LuwuDynamics one only in the motor fit and armature."""
    load_external_tasks()
    ft = load_cfg_from_registry("Replica-Velocity-Flat-MicroDuck-HD1910FT", "env_cfg_entry_point")
    lw = load_cfg_from_registry("Replica-Velocity-Flat-MicroDuck-HD1910", "env_cfg_entry_point")
    for name in ("default", "backlash"):
        s_ft = getattr(ft.scene.robot, name).actuators["servos"]
        s_lw = getattr(lw.scene.robot, name).actuators["servos"]
        assert s_ft.motor.kt == c.FT_KT and s_ft.motor.resistance == c.FT_RESISTANCE
        assert s_ft.motor.error_gain == c.FT_ERROR_GAIN and s_ft.motor.max_pwm == c.FT_MAX_PWM
        assert s_ft.motor.max_current == 0.0 and s_ft.armature == c.FT_ARMATURE
        for attr in ("kp_fw", "vin", "vin_range", "vin_drop_gain_range", "vin_min", "min_delay", "max_delay"):
            assert getattr(s_ft, attr) == getattr(s_lw, attr), attr
        assert (s_ft.backlash_joint_template is not None) == (name == "backlash")
    assert list(vars(ft.observations.policy)) == list(vars(lw.observations.policy))
    assert list(vars(ft.rewards)) == list(vars(lw.rewards))
    assert ft.events.mass_inertia.params == lw.events.mass_inertia.params
    agent = load_cfg_from_registry("Replica-Velocity-Flat-MicroDuck-HD1910FT", "rsl_rl_cfg_entry_point")
    assert agent.algorithm.symmetry_cfg is not None
