"""UI draft conversion and previews; the generator owns clinical semantics."""
from datetime import date, datetime
from copy import deepcopy

from hl7_demo.reality_config import load_generation_config


def default_draft():
    cfg = load_generation_config()
    cfg["encounters_per_patient"] = 3
    return {"name": "Allergy exercise", "count": 3, "cutoff": date.today().isoformat(),
            "seed": 43, "exercise": True, "config": cfg}


def draft_from_snapshot(snapshot, name=""):
    g = snapshot["generation"]
    return {"name": name + " — repeat" if name else "Repeated reality",
            "count": g["count"], "cutoff": g["as_of"],
            "seed": g.get("medication_allergy_seed"), "exercise": g["exercise_reactions"],
            "config": load_generation_config(overrides=deepcopy(g["config"]))}


def validate_draft(draft):
    cfg = load_generation_config(overrides=draft["config"])
    count = draft["count"]
    if type(count) is not int or not 1 <= count <= 1000:
        raise ValueError("Workbench patient limit: 1–1,000")
    visits = cfg["encounters_per_patient"]
    if not 1 <= visits <= 30 or count * visits > 10000:
        raise ValueError("Workbench limit: 1–30 encounters per patient and 10,000 encounters per run")
    cutoff = datetime.fromisoformat(draft["cutoff"])
    if cutoff.tzinfo is not None:
        raise ValueError("Use a timezone-naive history cutoff")
    if len(draft["name"].strip()) > 120:
        raise ValueError("Dataset name must be at most 120 characters")
    return cfg


def population_preview(count, cfg, exercise):
    visits = cfg["encounters_per_patient"]
    result = {"Patients": count, "Encounters": count * visits}
    if exercise:
        result.update({"Susceptibilities": count, "Administrations": count * visits,
                       "Allergic reactions": count * ((visits + 2) // 3),
                       "Nonallergic reactions": count * ((visits + 1) // 3),
                       "No-reaction outcomes": count * (visits // 3)})
    return result
