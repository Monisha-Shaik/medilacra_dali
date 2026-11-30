"""JSON generation controls; no external services."""
import json
from pathlib import Path

from .medication_reference import load_allergens, probability

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config/generation.json"


def load_generation_config(path: Path | None = None, overrides: dict | None = None) -> dict:
    defaults = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    supplied = json.loads(path.read_text(encoding="utf-8")) if path else {}
    changes = {**supplied, **(overrides or {})}
    if changes.keys() - defaults.keys():
        raise ValueError(f"Unknown configuration keys: {changes.keys() - defaults.keys()}")
    cfg = {**defaults, **changes}
    if cfg["schema_version"] != 1:
        raise ValueError("Unsupported configuration schema")
    for key in ("allergy_probability", "allergen_order_probability", "administration_probability",
                "self_administration_probability", "reaction_probability", "nonallergic_probability"):
        if isinstance(cfg[key], bool) or not isinstance(cfg[key], (int, float)):
            raise ValueError(f"Invalid probability: {key}")
        probability(cfg[key])
    for key in ("encounters_per_patient", "history_days", "observation_hours", "max_allergies"):
        if type(cfg[key]) is not int or cfg[key] < (0 if key == "max_allergies" else 1):
            raise ValueError(f"Invalid count: {key}")
    if cfg["max_allergies"] > len(load_allergens()):
        raise ValueError("Too many distinct allergens")
    for key, lower in (("orders_per_encounter", 0), ("resolution_minutes", 1)):
        values = cfg[key]
        if not isinstance(values, list) or len(values) != 2 or any(type(v) is not int for v in values):
            raise ValueError(f"Invalid range: {key}")
        if not lower <= values[0] <= values[1]:
            raise ValueError(f"Invalid range: {key}")
    if type(cfg["allow_repeat_medications"]) is not bool:
        raise ValueError("allow_repeat_medications must be boolean")
    return cfg


def load_dali_profile() -> dict:
    return json.loads((ROOT / "data/scenario_profiles/DALI_General.json").read_text(encoding="utf-8"))
