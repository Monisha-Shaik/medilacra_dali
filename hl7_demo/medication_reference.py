"""Small local reference catalogs; identifiers are internal, not terminology codes."""
import json
from pathlib import Path
from random import Random
from datetime import datetime
from uuid import UUID

REF_DIR = Path(__file__).resolve().parents[1] / "ref"


def load_catalog(name: str, key: str) -> dict:
    rows = json.loads((REF_DIR / (name + ".json")).read_text(encoding="utf-8"))
    result = {row[key]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate identifiers in {name}")
    return result


def load_medications() -> dict:
    return load_catalog("medications", "medication_id")


def load_allergens() -> dict:
    return load_catalog("allergens", "allergen_id")


def load_reactions() -> dict:
    return load_catalog("reactions", "reaction_id")


def load_allergic_manifestations() -> dict:
    return {key: row for key, row in load_reactions().items()
            if row["synthetic_use"] == "allergic"}


def load_nonallergic_manifestations() -> dict:
    return {key: row for key, row in load_reactions().items()
            if row["synthetic_use"] == "nonallergic"}


def new_id(prefix: str, rng: Random) -> str:
    return f"{prefix}-{UUID(int=rng.getrandbits(128), version=4)}"


def timestamp(value: datetime) -> str:
    # Match the baseline's timezone-naive, second-resolution timestamps.
    return value.isoformat(sep=" ", timespec="seconds")


def probability(value: float) -> None:
    if not 0 <= value <= 1:
        raise ValueError("Probability must be between 0 and 1")


def active_at(allergy, when: datetime) -> bool:
    return (datetime.fromisoformat(allergy.onset_at) <= when
            and (allergy.resolved_at is None
                 or when < datetime.fromisoformat(allergy.resolved_at)))
