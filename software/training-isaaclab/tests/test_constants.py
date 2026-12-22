"""The Isaac Lab HD-1910 constants must equal the mjlab training's (no Isaac Lab needed)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
TRAINING = HERE.parent / "training"
sys.path.insert(0, str(HERE / "src"))
from microduck_hd1910_isaaclab import constants as c  # noqa: E402


def test_motor_fit_matches_json():
    fit = json.loads((TRAINING / "src/mjlab_microduck/robot/hd1910/1910_m6.json").read_text())
    assert fit["actuator"] == "sts3215" and fit["model"] == "m6"
    for key in ("kt", "armature", "friction_base", "friction_stribeck", "friction_viscous",
                "dtheta_stribeck", "alpha", "load_friction_motor", "load_friction_external",
                "load_friction_motor_stribeck", "load_friction_external_stribeck",
                "load_friction_motor_quad", "load_friction_external_quad", "error_gain_ratio"):
        assert getattr(c, key.upper()) == fit[key], key
    assert c.RESISTANCE == fit["R"]
    assert c.ERROR_GAIN == pytest.approx(0.166 * fit["error_gain_ratio"])


FT_JSON = HERE / "params/feetech_hd1910_7_4V_m6.json"
FT_SHA256 = "81a441fb921130bcc9bcfbd9ee0c77e3c38d9ab758bc7e0559fb029c436355ba"  # docs/HD-1910-M6参数来源.md


def test_feetech_fit_matches_json():
    import hashlib

    assert hashlib.sha256(FT_JSON.read_bytes()).hexdigest() == FT_SHA256
    fit = json.loads(FT_JSON.read_text())
    assert fit["actuator"] == "hd1910" and fit["model"] == "m6"
    for key in ("kt", "armature", "friction_base", "friction_stribeck", "friction_viscous",
                "dtheta_stribeck", "alpha", "load_friction_motor", "load_friction_external",
                "load_friction_motor_stribeck", "load_friction_external_stribeck",
                "load_friction_motor_quad", "load_friction_external_quad"):
        assert getattr(c, "FT_" + key.upper()) == fit[key], key
    assert c.FT_RESISTANCE == fit["R"]
    # Feetech HD1910Actuator: error_gain 0.163, max_pwm 0.97, no error_gain_ratio, no rate limiter.
    assert "error_gain_ratio" not in fit and "max_velocity" not in fit
    assert c.FT_ERROR_GAIN == 0.163 and c.FT_MAX_PWM == 0.97


def _mjlab_constants():
    import ast

    path = TRAINING / "src/mjlab_microduck/tasks/microduck_hd1910_env_cfg.py"
    out = {}
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


def test_training_settings_match_mjlab():
    m = _mjlab_constants()
    assert m["HD1910_KP_FW"] == c.KP_FW
    assert m["HD1910_VIN_RANGE"] == c.VIN_RANGE
    assert m["HD1910_VIN_DROP_GAIN_RANGE"] == c.VIN_DROP_GAIN_RANGE
    assert m["HD1910_VIN_MIN"] == c.VIN_MIN
    assert m["HD1910_DEFAULT_MASS_KG"] == c.DEFAULT_MASS_KG
    assert m["HD1910_MASS_ENV_VAR"] == c.MASS_ENV_VAR
    assert m["HD1910_MASS_DR_RANGE"] == c.MASS_DR_RANGE
    assert m["HD1910_DELAY_LAG"] == c.DELAY_LAG
    assert m["XL330_MODEL_MASS_KG"] == c.XL330_MODEL_MASS_KG


def test_mass_env_var(monkeypatch):
    monkeypatch.delenv(c.MASS_ENV_VAR, raising=False)
    assert c.total_mass_kg() == 0.820
    monkeypatch.setenv(c.MASS_ENV_VAR, "0.85")
    assert c.total_mass_kg() == 0.85
    monkeypatch.setenv(c.MASS_ENV_VAR, "850")
    with pytest.raises(ValueError):
        c.total_mass_kg()
