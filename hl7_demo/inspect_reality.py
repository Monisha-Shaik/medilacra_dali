"""Inspect raw synthetic patient, encounter, medication and allergy records as JSON."""
import argparse
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from random import Random
from uuid import uuid4
import subprocess

from .generators import gen_patient
from .allergies import gen_allergies, gen_allergic_reactions
from .medications import gen_medication_orders, gen_medication_administrations
from .medication_reference import (
    load_medications, load_allergens, load_reactions, load_allergic_manifestations,
)
from .outcomes import gen_medication_outcomes
from .longitudinal import gen_encounter_history
from .reality_config import load_generation_config, load_dali_profile


def source_provenance():
    """Capture generation-time revision, not the later importer's revision."""
    root = Path(__file__).resolve().parents[1]
    try:
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                           text=True, stderr=subprocess.DEVNULL).strip()
        status = subprocess.check_output(["git", "status", "--porcelain"], cwd=root,
                                         text=True, stderr=subprocess.DEVNULL)
        return {"source_revision": revision, "source_dirty": bool(status.strip())}
    except (OSError, subprocess.CalledProcessError):
        return {"source_revision": None, "source_dirty": None}


def generate(count: int, seed: int | None = None, exercise_reactions: bool = False,
             *, encounters_per_patient: int | None = None,
             as_of: str | None = None, config_path: Path | None = None,
             config_overrides: dict | None = None) -> dict:
    if count < 1:
        raise ValueError("Patient count must be positive")
    overrides = dict(config_overrides or {})
    if encounters_per_patient is not None:
        overrides["encounters_per_patient"] = encounters_per_patient
    cfg = load_generation_config(config_path, overrides)
    cutoff = datetime.fromisoformat(as_of) if as_of else datetime.now().replace(microsecond=0)
    if cutoff.tzinfo is not None:
        raise ValueError("Use a timezone-naive as_of, matching inherited encounter timestamps")
    rng = Random(seed)
    profile = load_dali_profile()
    allergen_ids = list(load_allergens())
    manifestations = list(load_allergic_manifestations())
    output = {
        "generation": {
            "run_id": str(uuid4()), **source_provenance(),
            "count": count, "medication_allergy_seed": seed,
            "exercise_reactions": exercise_reactions,
            "as_of": cutoff.isoformat(sep=" "),
            "config": cfg, "encounter_profile": profile["profile_name"],
            "scope": "synthetic raw reality; no clinical inference",
            "exercise_pattern": ["allergic_reaction", "nonallergic_reaction", "no_reaction"]
                                if exercise_reactions else None,
        },
        "medications": list(load_medications().values()),
        "allergens": list(load_allergens().values()),
        "reactions": list(load_reactions().values()),
        "patients": [], "encounters": [], "patient_allergies": [],
        "medication_orders": [], "medication_administrations": [],
        "allergic_reactions": [], "medication_outcomes": [],
    }
    def append(key, rows):
        output[key].extend(asdict(row) for row in rows)

    for i in range(count):
        p = gen_patient()
        encounters = gen_encounter_history(
            p, count=cfg["encounters_per_patient"], history_days=cfg["history_days"],
            as_of=cutoff, observation_hours=cfg["observation_hours"],
            max_resolution_minutes=cfg["resolution_minutes"][1], profile=profile, rng=rng,
        )
        # One susceptibility history per patient, not one per encounter.
        allergies = gen_allergies(
            p, as_of=encounters[0].admit_datetime, rng=rng,
            allergy_probability=cfg["allergy_probability"], max_allergies=cfg["max_allergies"],
            allergen_ids=[allergen_ids[i % len(allergen_ids)]] if exercise_reactions else None,
        )
        append("patients", [p])
        append("encounters", encounters)
        append("patient_allergies", allergies)
        for j, e in enumerate(encounters):
            # The optional exercise is a controlled mechanism test, not a clinical workflow.
            step = j % 3
            order_probability = (0 if step == 1 else 1) if exercise_reactions else cfg["allergen_order_probability"]
            reaction_probability = (1 if step == 0 else 0) if exercise_reactions else cfg["reaction_probability"]
            nonallergic_probability = (1 if step == 1 else 0) if exercise_reactions else cfg["nonallergic_probability"]
            orders = gen_medication_orders(
                p, e, allergies, rng=rng,
                count=1 if exercise_reactions else rng.randint(*cfg["orders_per_encounter"]),
                allergen_order_probability=order_probability,
                allow_repeat_medications=cfg["allow_repeat_medications"],
            )
            administrations = gen_medication_administrations(
                p, e, orders, rng=rng,
                administration_probability=1 if exercise_reactions else cfg["administration_probability"],
                self_administration_probability=cfg["self_administration_probability"],
            )
            reactions = gen_allergic_reactions(
                p, administrations, allergies, rng=rng, reaction_probability=reaction_probability,
                encounter=e, reaction_id=manifestations[i % len(manifestations)] if exercise_reactions else None,
                resolution_minutes=tuple(cfg["resolution_minutes"]),
            )
            outcomes = gen_medication_outcomes(
                p, administrations, reactions, rng=rng,
                nonallergic_probability=nonallergic_probability,
                observation_hours=cfg["observation_hours"],
                resolution_minutes=tuple(cfg["resolution_minutes"]),
            )
            append("medication_orders", orders)
            append("medication_administrations", administrations)
            append("allergic_reactions", reactions)
            append("medication_outcomes", outcomes)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patients", type=int, default=3)
    parser.add_argument("--seed", type=int, default=None,
                        help="Controls new generation choices and IDs, not complete inherited randomness")
    parser.add_argument("--exercise-reactions", action="store_true",
                        help="Cycle matched allergic reaction, nonallergic reaction, matched no reaction")
    parser.add_argument("--encounters-per-patient", type=int, default=None)
    parser.add_argument("--as-of", help="Timezone-naive synthetic history cutoff, default now")
    parser.add_argument("--config", type=Path, default=None, help="JSON overrides for generation defaults")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    result = generate(args.patients, args.seed, args.exercise_reactions,
                      encounters_per_patient=args.encounters_per_patient,
                      as_of=args.as_of, config_path=args.config)
    payload = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
        print(f"Wrote {args.out}")
        for key, rows in result.items():
            if isinstance(rows, list):
                print(f"{key:30} {len(rows):6}")
        from collections import Counter
        print("Outcome counts:", dict(Counter(o["outcome_type"] for o in result["medication_outcomes"])))
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
