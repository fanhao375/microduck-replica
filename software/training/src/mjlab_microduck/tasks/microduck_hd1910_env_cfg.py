"""Microduck geometry with LuwuDynamics' public 1910 M6 actuator baseline.

Parameters and provenance: robot/hd1910/. This does not replace the robot's
calibration or runtime gain/IMU integration.

Feetech-replica adjustments (2026-11-23), all local to the HD1910 tasks:

* Mass: the Microduck MJCF is the XL330 build (0.737 kg). The Feetech build is
  heavier (~0.820 kg reported for the HD1910 replica). Every robot body's mass
  AND inertia are scaled by the same factor so the total matches
  ``HD1910_TOTAL_MASS_KG`` (CoM positions unchanged). This is a uniform
  approximation until the real robot is weighed; override without editing code
  via the ``MICRODUCK_HD1910_MASS_KG`` environment variable (kg), set before
  ``uv run train/play`` and for ``scripts/infer_policy.py --hd1910``.
* Mass DR: the base recipe randomizes only ``trunk_base`` by ±5% (≈±1.4% of
  total). HD1910 randomizes every robot body by ``HD1910_MASS_DR_RANGE``.
* Battery: a 2S Li pack runs ~8.4 V full to ~6.4 V cutoff, and the replica's
  bench logs showed servo-supply sag to 4.6–6.5 V under load, so the voltage
  DR is widened (``HD1910_VIN_*`` below).
"""

import math
import os
from copy import deepcopy
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Callable

import mujoco
from mjlab.envs import ManagerBasedRlEnvCfg
from mjlab.managers.scene_entity_config import SceneEntityCfg

from mjlab_microduck.actuator.feetech_bam import FeetechBamActuatorCfg
from .microduck_velocity_env_cfg import MicroduckRlCfg, make_microduck_velocity_env_cfg


HD1910_M6_JSON = Path(__file__).resolve().parents[1] / "robot" / "hd1910" / "1910_m6.json"

# --- Feetech replica physical parameters (edit here, or use the env var) ---
XL330_MODEL_MASS_KG = 0.7372  # total mass of the shipped MJCF (reference only)
HD1910_DEFAULT_MASS_KG = 0.820
HD1910_MASS_ENV_VAR = "MICRODUCK_HD1910_MASS_KG"
HD1910_MASS_DR_RANGE = (0.90, 1.10)  # per-body mass+inertia scale, all robot bodies
HD1910_KP_FW = 5.0
HD1910_VIN_RANGE = (6.4, 8.4)  # 2S Li: cutoff .. full charge (was 7.4–8.0)
HD1910_VIN_DROP_GAIN_RANGE = (0.0, 0.4)  # V/Nm load sag, V = vin - gain*sum|tau| (was 0–0.2)
HD1910_VIN_MIN = 5.0  # floor after sag (was 7.0); bench saw 4.6–6.5 V dips
HD1910_DELAY_LAG = (3, 6)  # sim steps (5 ms each)


def hd1910_total_mass_kg() -> float:
    """Target total robot mass [kg]: env var override, else the default."""
    raw = os.environ.get(HD1910_MASS_ENV_VAR, "").strip()
    if not raw:
        return HD1910_DEFAULT_MASS_KG
    mass = float(raw)
    if not 0.3 <= mass <= 2.0:
        raise ValueError(f"{HD1910_MASS_ENV_VAR}={raw} kg is outside a plausible 0.3–2.0 kg")
    return mass


def scale_spec_mass(spec: mujoco.MjSpec, total_mass_kg: float) -> float:
    """Scale every body's mass and inertia so the bodies sum to ``total_mass_kg``.

    Uniform density scale: CoM positions and inertia orientation are unchanged.
    Returns the applied factor. Works on a robot-only spec (world body has no mass).
    """
    bodies = [b for b in spec.bodies if b.name != "world"]
    current = sum(b.mass for b in bodies)
    if current <= 0:
        raise ValueError("spec has no body mass to scale")
    factor = total_mass_kg / current
    for b in bodies:
        b.mass = b.mass * factor
        b.inertia = b.inertia * factor
        b.fullinertia = b.fullinertia * factor
    return factor


def _scaled_spec(base_spec_fn: Callable[[], mujoco.MjSpec], total_mass_kg: float) -> mujoco.MjSpec:
    spec = base_spec_fn()
    scale_spec_mass(spec, total_mass_kg)
    return spec


def hd1910_spec_fn(base_spec_fn: Callable[[], mujoco.MjSpec]) -> Callable[[], mujoco.MjSpec]:
    """Wrap a Microduck spec_fn so the compiled robot has the Feetech mass."""
    return partial(_scaled_spec, base_spec_fn, hd1910_total_mass_kg())


def apply_hd1910_mass_dr(cfg: ManagerBasedRlEnvCfg) -> None:
    term = cfg.events.get("randomize_mass_inertia")
    if term is None:
        return
    lo, hi = HD1910_MASS_DR_RANGE
    term.params["asset_cfg"] = SceneEntityCfg("robot", body_names=(".*",))
    term.params["alpha_range"] = (math.log(lo) / 2.0, math.log(hi) / 2.0)


def make_hd1910_actuator_cfg() -> FeetechBamActuatorCfg:
    return FeetechBamActuatorCfg(
        json_path=str(HD1910_M6_JSON),
        target_names_expr=(r"^(?!passive_).*",),
        kp_fw=HD1910_KP_FW,
        vin_range=HD1910_VIN_RANGE,
        vin_drop_gain_range=HD1910_VIN_DROP_GAIN_RANGE,
        vin_min=HD1910_VIN_MIN,
        delay_min_lag=HD1910_DELAY_LAG[0],
        delay_max_lag=HD1910_DELAY_LAG[1],
    )


def make_microduck_hd1910_velocity_env_cfg(
    play: bool = False,
    rough: bool = False,
) -> ManagerBasedRlEnvCfg:
    cfg = make_microduck_velocity_env_cfg(play=play, rough=rough)
    # The base factory uses a module-level EntityCfg shared by other tasks.
    # Copy before replacing actuators, including nested home-pose dictionaries.
    robot = deepcopy(cfg.scene.entities["robot"])
    assert robot.articulation is not None
    robot.articulation.actuators = (make_hd1910_actuator_cfg(),)
    robot.spec_fn = hd1910_spec_fn(robot.spec_fn)
    cfg.scene.entities["robot"] = robot
    apply_hd1910_mass_dr(cfg)
    return cfg


MicroduckHD1910RlCfg = replace(
    deepcopy(MicroduckRlCfg),
    experiment_name="microduck_hd1910_velocity",
    run_name="hd1910_m6_luwu",
    logger="tensorboard",
)
