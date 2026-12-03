"""Controlled clinical reality fixtures using the existing snapshot contract.

The catalog describes synthetic events, not prescribing guidance or allergy biology.
No inherited random demographics, IDs, clocks or encounter generation are used.
"""
import argparse
from dataclasses import asdict
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .inspect_reality import source_provenance
from .medication_reference import load_medications, load_allergens, load_reactions, timestamp
from .models import (Patient, Encounter, PatientAllergy, MedicationOrder,
                     MedicationAdministration, AllergicReaction, MedicationOutcome)
from .reality_config import load_generation_config, load_dali_profile
from storage_dali import canonical_json, validate_snapshot

CATALOG = Path(__file__).resolve().parents[1] / "config/scenarios/reality.json"


def fixture_catalog():
    value = json.loads(CATALOG.read_text(encoding="utf-8"))
    if value["schema_version"] != 1:
        raise ValueError("Unsupported controlled fixture catalog")
    return value


def fixture_options():
    return {row["id"]: row["name"] for row in fixture_catalog()["fixtures"]}


def _id(case, kind, index=0):
    return str(uuid5(NAMESPACE_URL, f"medilacra-dali:reality:v1:{case}:{kind}:{index}"))


def _patient(case):
    return Patient(
        patient_id=_id(case, "patient"), patient_name=f"Fixture {case}",
        date_of_birth="1980-01-01", sex="F", gender="F", race="Unknown",
        ethnicity="Unknown", marital_status="Unknown", language="English",
        employer="Not recorded", ssn="000-00-0000", address="1 Synthetic Way",
        phone="978-555-0100", email=f"{case.lower()}@example.invalid",
        zip_code="01876", city="Tewksbury", state="MA",
    )


def _encounter(case, patient, index, start):
    return Encounter(
        encounter_id=_id(case, "encounter", index), patient_id=patient.patient_id,
        visit_number=_id(case, "visit", index), account_number=_id(case, "account", index),
        patient_class="OUTPATIENT", assigned_patient_location="OP_MED",
        admit_datetime=timestamp(start), discharge_datetime=timestamp(start + timedelta(hours=4)),
        hospital_service="MED", admit_source="1", discharge_disposition="01",
        ordering_provider_id=_id(case, "ordering-provider"), ordering_provider_name="Synthetic Ordering Provider",
        attending_provider_id=_id(case, "attending-provider"), attending_provider_name="Synthetic Attending Provider",
        attending_provider_taxonomy="207R00000X", attending_provider_specialty="Internal Medicine",
        mid_level_provider_id=_id(case, "mid-level-provider"), mid_level_provider_name="Synthetic Mid-level Provider",
        referring_provider_id=_id(case, "referring-provider"), referring_provider_name="Synthetic Referring Provider",
        placer_order_number=_id(case, "placer", index), filler_order_number=_id(case, "filler", index),
        place_of_service_code="22", place_of_service_description="On Campus-Outpatient Hospital",
    )


def generate_fixture(case: str) -> dict:
    """Construct one independently inspectable deterministic patient history.

    A fixture is not a stochastic generation execution. Its run identity is
    stable for identical snapshot content including software provenance.
    """
    catalog = fixture_catalog()
    matches = [row for row in catalog["fixtures"] if row["id"] == case]
    if len(matches) != 1:
        raise ValueError(f"Unknown or duplicate fixture: {case}")
    spec = matches[0]
    meds, allergens, reactions = load_medications(), load_allergens(), load_reactions()
    hours = catalog["observation_hours"]
    cfg = load_generation_config(overrides={
        "encounters_per_patient": len(spec["visits"]), "observation_hours": hours,
    })
    patient = _patient(case)
    susceptibilities = [
        PatientAllergy(_id(case, "allergy", i), patient.patient_id, a["allergen_id"], a["onset_at"], None)
        for i, a in enumerate(spec["susceptibilities"])
    ]
    by_ingredient = {allergens[a.allergen_id]["ingredient_id"]: a for a in susceptibilities}
    if len(by_ingredient) != len(susceptibilities):
        raise ValueError("Duplicate susceptibility ingredient")
    result = {
        "generation": {
            **source_provenance(), "count": 1, "medication_allergy_seed": None,
            "exercise_reactions": False, "exercise_pattern": None,
            "as_of": catalog["as_of"], "config": cfg,
            "encounter_profile": load_dali_profile()["profile_name"],
            "fixture_id": case, "fixture_catalog_version": catalog["schema_version"],
            "fixture_spec_sha256": sha256(canonical_json(spec).encode()).hexdigest(),
            "scope": "controlled synthetic reality; explicit events override stochastic configuration",
        },
        "medications": list(meds.values()), "allergens": list(allergens.values()),
        "reactions": list(reactions.values()), "patients": [asdict(patient)],
        "patient_allergies": [asdict(a) for a in susceptibilities],
        "encounters": [], "medication_orders": [], "medication_administrations": [],
        "allergic_reactions": [], "medication_outcomes": [],
    }
    for i, visit in enumerate(spec["visits"]):
        start = datetime.fromisoformat(visit["date"] + " 09:00:00")
        encounter = _encounter(case, patient, i, start)
        med = meds[visit["medication_id"]]
        kind = visit["outcome"]
        if kind not in {"order_only", "no_reaction", "allergic_reaction", "nonallergic_reaction"}:
            raise ValueError(f"Unknown fixture outcome: {kind}")
        order = MedicationOrder(
            _id(case, "order", i), patient.patient_id, encounter.encounter_id,
            med["medication_id"], encounter.ordering_provider_id,
            timestamp(start + timedelta(minutes=10)), float(med["strength"]),
            med["strength_unit"], med["route"], "active" if kind == "order_only" else "completed",
        )
        result["encounters"].append(asdict(encounter))
        result["medication_orders"].append(asdict(order))
        if kind == "order_only":
            continue
        exposed = start + timedelta(minutes=20)
        admin = MedicationAdministration(
            _id(case, "administration", i), patient.patient_id, encounter.encounter_id,
            order.order_id, order.medication_id, timestamp(exposed), order.dose,
            order.dose_unit, order.route, encounter.attending_provider_id, "provider",
        )
        outcome = MedicationOutcome(
            _id(case, "outcome", i), patient.patient_id, admin.administration_id,
            timestamp(exposed), timestamp(exposed + timedelta(hours=hours)), kind,
        )
        onset, resolved = timestamp(exposed + timedelta(minutes=15)), timestamp(exposed + timedelta(hours=2))
        if kind == "allergic_reaction":
            allergy = by_ingredient.get(med["ingredient_id"])
            if allergy is None:
                raise ValueError("Fixture allergic event requires matching susceptibility")
            reaction = AllergicReaction(
                _id(case, "reaction", i), allergy.allergy_id, patient.patient_id,
                encounter.encounter_id, admin.administration_id, visit["manifestation"],
                onset, resolved, visit["severity"],
            )
            if reaction.severity not in {"mild", "moderate", "severe"}:
                raise ValueError("Invalid fixture reaction severity")
            result["allergic_reactions"].append(asdict(reaction))
            outcome.allergic_reaction_event_id = reaction.reaction_event_id
        elif kind == "nonallergic_reaction":
            outcome.nonallergic_reaction_id = "RXN-004"
            outcome.nonallergic_onset_at = onset
            outcome.nonallergic_resolved_at = resolved
            outcome.nonallergic_severity = "mild"
        result["medication_administrations"].append(asdict(admin))
        result["medication_outcomes"].append(asdict(outcome))
    validate_snapshot(result)
    digest = sha256(canonical_json(result).encode()).hexdigest()
    result["generation"]["run_id"] = str(uuid5(NAMESPACE_URL, "medilacra-dali:fixture:" + digest))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", choices=fixture_options())
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    payload = json.dumps(generate_fixture(args.fixture), indent=2, ensure_ascii=False) + "\n"
    if args.out is None:
        print(payload, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.exists() and args.out.read_text(encoding="utf-8") != payload:
            parser.error("Refusing to overwrite a different snapshot")
        args.out.write_text(payload, encoding="utf-8")
        print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
