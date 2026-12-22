"""HD-1910 variants of Isaac Lab's MicroDuck velocity tasks.

Same MDP (obs 61D, rewards, commands, terrain) as ``IsaacContrib-Velocity-*-MicroDuck``; only the
robot changes: HD-1910 BAM servos (kp_fw 5, 2S battery sag) and the Feetech mass.
"""

from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.utils.configclass import configclass

from isaaclab_tasks.contrib.microduck.agents.rsl_rl_ppo_cfg import (
    MicroDuckPPORunnerCfg,
    MicroDuckRoughSymmetricPPORunnerCfg,
    MicroDuckSymmetricPPORunnerCfg,
)
from isaaclab_tasks.contrib.microduck.flat_env_cfg import (
    EventsCfg,
    MicroDuckSceneCfg,
    MicroDuckVelocityFlatEnvCfg,
)
from isaaclab_tasks.contrib.microduck.rough_env_cfg import MicroDuckRoughSceneCfg, MicroDuckVelocityRoughEnvCfg
from isaaclab_tasks.utils import preset

from . import constants as c
from .events import scale_robot_mass
from .robot import (
    MICRODUCK_HD1910_BACKLASH_CFG,
    MICRODUCK_HD1910_CFG,
    MICRODUCK_HD1910_FT_BACKLASH_CFG,
    MICRODUCK_HD1910_FT_CFG,
)

_ROBOT = preset(
    default=MICRODUCK_HD1910_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot"),
    backlash=MICRODUCK_HD1910_BACKLASH_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot"),
)
# Same robot with Feetech's own m6 fit instead of LuwuDynamics'.
_ROBOT_FT = preset(
    default=MICRODUCK_HD1910_FT_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot"),
    backlash=MICRODUCK_HD1910_FT_BACKLASH_CFG.replace(prim_path="{ENV_REGEX_NS}/Robot"),
)


@configclass
class HD1910SceneCfg(MicroDuckSceneCfg):
    robot = _ROBOT


@configclass
class HD1910RoughSceneCfg(MicroDuckRoughSceneCfg):
    robot = _ROBOT


@configclass
class HD1910FTSceneCfg(MicroDuckSceneCfg):
    robot = _ROBOT_FT


@configclass
class HD1910EventsCfg(EventsCfg):
    # Upstream scales trunk_base only by 0.95-1.05. Here every body is scaled once at startup to the
    # Feetech mass (target / the USD's own total), times U(0.90, 1.10) per body.
    mass_inertia = EventTerm(
        func=scale_robot_mass,
        mode="startup",
        params={
            "asset_cfg": SceneEntityCfg("robot", body_names=[".*"]),
            "target_mass_kg": c.total_mass_kg(),
            "dr_range": c.MASS_DR_RANGE,
        },
    )


@configclass
class HD1910VelocityFlatEnvCfg(MicroDuckVelocityFlatEnvCfg):
    scene: HD1910SceneCfg = HD1910SceneCfg(num_envs=4096, env_spacing=2.0)
    events: HD1910EventsCfg = HD1910EventsCfg()


@configclass
class HD1910FTVelocityFlatEnvCfg(MicroDuckVelocityFlatEnvCfg):
    """Flat task with the Feetech m6 fit; everything else equals HD1910VelocityFlatEnvCfg."""

    scene: HD1910FTSceneCfg = HD1910FTSceneCfg(num_envs=4096, env_spacing=2.0)
    events: HD1910EventsCfg = HD1910EventsCfg()


@configclass
class HD1910VelocityRoughEnvCfg(MicroDuckVelocityRoughEnvCfg):
    scene: HD1910RoughSceneCfg = HD1910RoughSceneCfg(num_envs=16384, env_spacing=2.0)
    events: HD1910EventsCfg = HD1910EventsCfg()


@configclass
class HD1910FlatPPORunnerCfg(MicroDuckPPORunnerCfg):
    experiment_name = preset(default="microduck_hd1910_flat", backlash="microduck_hd1910_flat_backlash")


@configclass
class HD1910FlatSymmetricPPORunnerCfg(MicroDuckSymmetricPPORunnerCfg):
    experiment_name = preset(
        default="microduck_hd1910_flat_symmetry", backlash="microduck_hd1910_flat_backlash_symmetry"
    )


@configclass
class HD1910FTFlatSymmetricPPORunnerCfg(MicroDuckSymmetricPPORunnerCfg):
    experiment_name = preset(
        default="microduck_hd1910ft_flat_symmetry", backlash="microduck_hd1910ft_flat_backlash_symmetry"
    )


@configclass
class HD1910RoughSymmetricPPORunnerCfg(MicroDuckRoughSymmetricPPORunnerCfg):
    experiment_name = preset(
        default="microduck_hd1910_rough_symmetry", backlash="microduck_hd1910_rough_backlash_symmetry"
    )
