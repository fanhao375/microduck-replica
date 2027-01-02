"""Startup event that sets the Feetech mass from the asset's own mass, then randomizes per body."""

import logging

from isaaclab.envs.mdp import randomize_rigid_body_mass
from isaaclab.managers import ManagerTermBase

logger = logging.getLogger(__name__)


class scale_robot_mass(randomize_rigid_body_mass):
    """Scale every selected body by ``target_mass_kg / (asset total mass) * U(dr_range)``.

    The nominal factor is computed from the loaded USD masses (not a hard-coded 737 g), so it stays
    right if the asset changes. Mass and inertia are scaled together (``recompute_inertia``).
    """

    def __init__(self, cfg, env):
        # The parent __init__ validates its own params (mass_distribution_params, min_mass), which
        # this term computes at runtime instead.
        ManagerTermBase.__init__(self, cfg, env)
        lo, hi = cfg.params["dr_range"]
        if not 0 < lo <= hi:
            raise ValueError(f"dr_range must satisfy 0 < lo <= hi, got {cfg.params['dr_range']}")
        if cfg.params["target_mass_kg"] <= 0:
            raise ValueError("target_mass_kg must be positive")
        self.asset_cfg = cfg.params["asset_cfg"]
        self.asset = env.scene[self.asset_cfg.name]
        self.default_mass = None
        self.default_inertia = None

    def __call__(self, env, env_ids, asset_cfg, target_mass_kg, dr_range, recompute_inertia=True, min_mass=1e-6):
        total = float(self.asset.data.body_mass.torch[0].sum()) if self.default_mass is None else self._total
        self._total = total
        nominal = target_mass_kg / total
        if not getattr(self, "_logged", False):
            logger.warning(
                "HD1910 mass: asset %.4f kg -> %.4f kg (x%.4f), per-body DR %s", total, target_mass_kg, nominal, dr_range
            )
            self._logged = True
        super().__call__(
            env,
            env_ids,
            asset_cfg,
            mass_distribution_params=(nominal * dr_range[0], nominal * dr_range[1]),
            operation="scale",
            recompute_inertia=recompute_inertia,
            min_mass=min_mass,
        )
