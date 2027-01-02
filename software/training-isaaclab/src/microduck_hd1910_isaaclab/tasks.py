"""Gym registrations, loaded by ``isaaclab`` through the ``isaaclab.tasks`` entry point."""

import gymnasium as gym

_CFG = "microduck_hd1910_isaaclab.env_cfg"

gym.register(
    id="Replica-Velocity-Flat-MicroDuck-HD1910",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{_CFG}:HD1910VelocityFlatEnvCfg",
        "rsl_rl_cfg_entry_point": f"{_CFG}:HD1910FlatPPORunnerCfg",
        "rsl_rl_with_symmetry_cfg_entry_point": f"{_CFG}:HD1910FlatSymmetricPPORunnerCfg",
    },
)

# Feetech's own m6 fit. Symmetry is the default here: without it the flat HD1910 policy walked asymmetrically.
gym.register(
    id="Replica-Velocity-Flat-MicroDuck-HD1910FT",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{_CFG}:HD1910FTVelocityFlatEnvCfg",
        "rsl_rl_cfg_entry_point": f"{_CFG}:HD1910FTFlatSymmetricPPORunnerCfg",
        "rsl_rl_with_symmetry_cfg_entry_point": f"{_CFG}:HD1910FTFlatSymmetricPPORunnerCfg",
    },
)

gym.register(
    id="Replica-Velocity-Rough-MicroDuck-HD1910",
    entry_point="isaaclab.envs:ManagerBasedRLEnv",
    disable_env_checker=True,
    kwargs={
        "env_cfg_entry_point": f"{_CFG}:HD1910VelocityRoughEnvCfg",
        "rsl_rl_cfg_entry_point": f"{_CFG}:HD1910RoughSymmetricPPORunnerCfg",
        "rsl_rl_with_symmetry_cfg_entry_point": f"{_CFG}:HD1910RoughSymmetricPPORunnerCfg",
    },
)
