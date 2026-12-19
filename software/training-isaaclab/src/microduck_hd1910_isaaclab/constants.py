"""HD-1910 servo fit and replica physical parameters, kept identical to the mjlab training.

Source of truth for the mjlab side: software/training/src/mjlab_microduck/tasks/microduck_hd1910_env_cfg.py
and software/training/src/mjlab_microduck/robot/hd1910/1910_m6.json (LuwuDynamics, Apache-2.0).
tests/test_constants.py checks both.
"""

import os

# --- BAM m6 fit of the HD-1910 (bam actuator type "sts3215"), from 1910_m6.json ---
KT = 0.6237611235393989
RESISTANCE = 4.910191564179625
ARMATURE = 0.0017819049974475338
FRICTION_BASE = 0.015803365327573494
FRICTION_STRIBECK = 0.009590058942953754
FRICTION_VISCOUS = 0.0003101648214055195
DTHETA_STRIBECK = 0.946465692532126
ALPHA = 1.5220506664931566
LOAD_FRICTION_MOTOR = 0.06851344455161522
LOAD_FRICTION_EXTERNAL = 0.15822186020023804
LOAD_FRICTION_MOTOR_STRIBECK = 0.12202539397513879
LOAD_FRICTION_EXTERNAL_STRIBECK = 0.07862542939514451
LOAD_FRICTION_MOTOR_QUAD = 0.001967982142115035
LOAD_FRICTION_EXTERNAL_QUAD = 0.0008854091803780388
ERROR_GAIN_RATIO = 1.321738701681577

# bam.feetech.STS3215Actuator firmware law: duty = (q* - q) * kp * 0.166 * error_gain_ratio,
# clipped to +-0.97, no current limiter. Isaac Lab's BAM drive has one error_gain, so fold the
# ratio in. The STS3215 goal-rate limiter uses max_velocity=100 rad/s in this fit (0.5 rad per
# 5 ms step), i.e. effectively off, so it is not modelled here.
STS3215_ERROR_GAIN = 0.166
ERROR_GAIN = STS3215_ERROR_GAIN * ERROR_GAIN_RATIO
MAX_PWM = 0.97
MAX_CURRENT = 0.0  # 0 disables the current limiter (STS3215 model has none)

# --- Feetech's own HD-1910 m6 fit (params/feetech_hd1910_7_4V_m6.json, ftservo-bam 79eff6d) ---
# Used by the "HD1910FT" tasks only. Feetech's HD1910Actuator is the plain BAM voltage-controlled law:
# duty = (q* - q) * kp * 0.163, clipped to +-0.97, no current limiter, no goal-rate limiter.
FT_KT = 0.5644993059031307
FT_RESISTANCE = 2.9664762312357853
FT_ARMATURE = 0.0018273861091867637
FT_FRICTION_BASE = 0.011950659296477161
FT_FRICTION_STRIBECK = 0.0
FT_FRICTION_VISCOUS = 0.004767196924056633
FT_DTHETA_STRIBECK = 0.716192604078371
FT_ALPHA = 4.248291402139783
FT_LOAD_FRICTION_MOTOR = 0.3534653049182988
FT_LOAD_FRICTION_EXTERNAL = 0.04335300722280222
FT_LOAD_FRICTION_MOTOR_STRIBECK = 1.6996676628765351e-06
FT_LOAD_FRICTION_EXTERNAL_STRIBECK = 0.14250972390583813
FT_LOAD_FRICTION_MOTOR_QUAD = 0.006861907376104702
FT_LOAD_FRICTION_EXTERNAL_QUAD = 0.009999951209775423
FT_ERROR_GAIN = 0.163
FT_MAX_PWM = 0.97

# --- Training settings (mirror microduck_hd1910_env_cfg.py) ---
KP_FW = 5.0
VIN = 7.4
VIN_RANGE = (6.4, 8.4)
VIN_DROP_GAIN_RANGE = (0.0, 0.4)
VIN_MIN = 5.0
DELAY_LAG = (3, 6)  # physics steps of 5 ms

XL330_MODEL_MASS_KG = 0.7372  # Microduck model total (XL330 build); reference only, the event reads the USD
DEFAULT_MASS_KG = 0.820
MASS_ENV_VAR = "MICRODUCK_HD1910_MASS_KG"
MASS_DR_RANGE = (0.90, 1.10)  # per-body multiplier around the Feetech nominal


def total_mass_kg() -> float:
    """Target robot mass [kg]: ``$MICRODUCK_HD1910_MASS_KG`` if set, else 0.820."""
    raw = os.environ.get(MASS_ENV_VAR, "").strip()
    if not raw:
        return DEFAULT_MASS_KG
    mass = float(raw)
    if not 0.3 <= mass <= 2.0:
        raise ValueError(f"{MASS_ENV_VAR}={raw} kg is outside a plausible 0.3-2.0 kg")
    return mass

