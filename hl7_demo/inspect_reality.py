"""Inspect raw synthetic patient, encounter, medication and allergy records as JSON."""
import argparse
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
from random import Random

from .generators import gen_patient, gen_encounter
from .allergies import gen_allergies, gen_allergic_reactions
from .medications import gen_medication_orders, gen_medication_administrations
from .medication_reference import load_medications, load_allergens, load_reactions


def generate(count: int, seed: int | None = None, exercise_reactions: bool = False) -> dict:
    if count < 1:
        raise ValueError("Patient count must be positive")
    rng = Random(seed)
    output = {
        "generation": {"count": count, "medication_allergy_seed": seed,
                       "exercise_reactions": exercise_reactions,
                       "scope": "synthetic raw reality; no clinical inference"},
        "medications": list(load_medications().values()),
        "allergens": list(load_allergens().values()),
        "reactions": list(load_reactions().values()),
        "patients": [], "encounters": [], "patient_allergies": [],
        "medication_orders": [], "medication_administrations": [],
        "allergic_reactions": [],
    }
    for i in range(count):
        p = gen_patient()
        e = gen_encounter(p.patient_id)
        ids = [list(load_allergens())[i % 3]] if exercise_reactions else None
        allergies = gen_allergies(p, as_of=e.admit_datetime, rng=rng, allergen_ids=ids)
        orders = gen_medication_orders(p, e, allergies, rng=rng,
                                       count=1 if exercise_reactions else None,
                                       allergen_order_probability=1 if exercise_reactions else 0)
        administrations = gen_medication_administrations(
            p, e, orders, rng=rng, administration_probability=1 if exercise_reactions else .8)
        reactions = gen_allergic_reactions(
            p, administrations, allergies, rng=rng,
            reaction_probability=1 if exercise_reactions else .8)
        # Attribute an encounter only if the event occurs within its bounds.
        for reaction in reactions:
            if (datetime.fromisoformat(e.admit_datetime)
                    <= datetime.fromisoformat(reaction.onset_at)
                    <= datetime.fromisoformat(e.discharge_datetime)):
                reaction.encounter_id = e.encounter_id
        for key, rows in (
            ("patients", [p]), ("encounters", [e]), ("patient_allergies", allergies),
            ("medication_orders", orders), ("medication_administrations", administrations),
            ("allergic_reactions", reactions),
        ):
            output[key].extend(asdict(row) for row in rows)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patients", type=int, default=3)
    parser.add_argument("--seed", type=int, default=None,
                        help="Controls only new medication/allergy random choices")
    parser.add_argument("--exercise-reactions", action="store_true",
                        help="Force one matched exposure and reaction per patient for inspection")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    result = generate(args.patients, args.seed, args.exercise_reactions)
    payload = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(payload, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
