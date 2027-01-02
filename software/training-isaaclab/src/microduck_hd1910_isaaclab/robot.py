"""Isaac Lab MicroDuck articulation with HD-1910 BAM servos instead of XL330."""

from isaaclab.actuators import BamActuatorCfg, BamMotorCfg
from isaaclab.utils import clone, replace

from isaaclab_assets.robots.microduck import MICRODUCK_BACKLASH_CFG, MICRODUCK_CFG

from . import constants as c

HD1910_MOTOR_CFG = BamMotorCfg(
    model="m6",
    kt=c.KT,
    resistance=c.RESISTANCE,
    error_gain=c.ERROR_GAIN,
    max_pwm=c.MAX_PWM,
    max_current=c.MAX_CURRENT,
    friction_base=c.FRICTION_BASE,
    friction_viscous=c.FRICTION_VISCOUS,
    friction_stribeck=c.FRICTION_STRIBECK,
    dtheta_stribeck=c.DTHETA_STRIBECK,
    alpha=c.ALPHA,
    load_friction_motor=c.LOAD_FRICTION_MOTOR,
    load_friction_external=c.LOAD_FRICTION_EXTERNAL,
    load_friction_motor_stribeck=c.LOAD_FRICTION_MOTOR_STRIBECK,
    load_friction_external_stribeck=c.LOAD_FRICTION_EXTERNAL_STRIBECK,
    load_friction_motor_quad=c.LOAD_FRICTION_MOTOR_QUAD,
    load_friction_external_quad=c.LOAD_FRICTION_EXTERNAL_QUAD,
)
"""HD-1910 m6 fit (LuwuDynamics 1910_m6.json, BAM 62bd8ce), mapped to Isaac Lab's BAM drive."""

HD1910_FT_MOTOR_CFG = BamMotorCfg(
    model="m6",
    kt=c.FT_KT,
    resistance=c.FT_RESISTANCE,
    error_gain=c.FT_ERROR_GAIN,
    max_pwm=c.FT_MAX_PWM,
    max_current=c.MAX_CURRENT,
    friction_base=c.FT_FRICTION_BASE,
    friction_viscous=c.FT_FRICTION_VISCOUS,
    friction_stribeck=c.FT_FRICTION_STRIBECK,
    dtheta_stribeck=c.FT_DTHETA_STRIBECK,
    alpha=c.FT_ALPHA,
    load_friction_motor=c.FT_LOAD_FRICTION_MOTOR,
    load_friction_external=c.FT_LOAD_FRICTION_EXTERNAL,
    load_friction_motor_stribeck=c.FT_LOAD_FRICTION_MOTOR_STRIBECK,
    load_friction_external_stribeck=c.FT_LOAD_FRICTION_EXTERNAL_STRIBECK,
    load_friction_motor_quad=c.FT_LOAD_FRICTION_MOTOR_QUAD,
    load_friction_external_quad=c.FT_LOAD_FRICTION_EXTERNAL_QUAD,
)
"""HD-1910 m6 fit by Feetech (ftservo-bam 79eff6d, HD1910Actuator law), mapped to Isaac Lab's BAM drive."""


def _with_hd1910(cfg, motor=HD1910_MOTOR_CFG, armature=c.ARMATURE):
    cfg = clone(cfg)
    cfg.actuators["servos"] = replace(
        cfg.actuators["servos"],  # keeps joint_names_expr and the backlash template
        motor=motor,
        armature=armature,
        kp_fw=c.KP_FW,
        vin=c.VIN,
        vin_range=c.VIN_RANGE,
        vin_drop_gain_range=c.VIN_DROP_GAIN_RANGE,
        vin_min=c.VIN_MIN,
        min_delay=c.DELAY_LAG[0],
        max_delay=c.DELAY_LAG[1],
    )
    return cfg


MICRODUCK_HD1910_CFG = _with_hd1910(MICRODUCK_CFG)
MICRODUCK_HD1910_BACKLASH_CFG = _with_hd1910(MICRODUCK_BACKLASH_CFG)
MICRODUCK_HD1910_FT_CFG = _with_hd1910(MICRODUCK_CFG, HD1910_FT_MOTOR_CFG, c.FT_ARMATURE)
MICRODUCK_HD1910_FT_BACKLASH_CFG = _with_hd1910(MICRODUCK_BACKLASH_CFG, HD1910_FT_MOTOR_CFG, c.FT_ARMATURE)
