"""Generate hidden patient susceptibility and actual allergic reaction events."""
from datetime import datetime, timedelta
from random import Random

from .models import Patient, Encounter, PatientAllergy, MedicationAdministration, AllergicReaction
from .medication_reference import (
    load_medications, load_allergens, load_allergic_manifestations, new_id, timestamp,
    probability, active_at,
)


def gen_allergies(
    patient: Patient, *, as_of: str, rng: Random | None = None,
    allergy_probability: float = 0.2, max_allergies: int = 2,
    allergen_ids: list[str] | None = None,
) -> list[PatientAllergy]:
    """Generate susceptibility existing as of a supplied timestamp.

    Explicit allergen IDs override random selection, including [] for no allergy.
    Allergy onset is a synthetic state transition, not an observed diagnosis.
    """
    rng = rng if rng is not None else Random()
    probability(allergy_probability)
    catalog = load_allergens()
    birth = datetime.fromisoformat(patient.date_of_birth)
    cutoff = datetime.fromisoformat(as_of)
    if cutoff < birth:
        raise ValueError("Allergy generation date precedes patient birth")
    if not isinstance(max_allergies, int) or not 0 <= max_allergies <= len(catalog):
        raise ValueError("Invalid maximum allergy count")
    if allergen_ids is None:
        if max_allergies == 0 or rng.random() >= allergy_probability:
            return []
        allergen_ids = rng.sample(list(catalog), rng.randint(1, max_allergies))
    if len(set(allergen_ids)) != len(allergen_ids) or any(i not in catalog for i in allergen_ids):
        raise ValueError("Duplicate or unknown allergen")
    return [
        PatientAllergy(
            new_id("ALL", rng), patient.patient_id, allergen_id,
            timestamp(birth + timedelta(seconds=rng.randint(0, int((cutoff-birth).total_seconds())))),
            None,
        )
        for allergen_id in allergen_ids
    ]


def gen_allergic_reactions(
    patient: Patient, administrations: list[MedicationAdministration],
    allergies: list[PatientAllergy], *, rng: Random | None = None,
    reaction_probability: float = 0.8, encounter: Encounter | None = None,
    reaction_id: str | None = None,
    resolution_minutes: tuple[int, int] = (30, 240),
) -> list[AllergicReaction]:
    """One possible manifestation per modeled exposure.

    Only ingredient-matched, active susceptibility can generate a reaction.
    The simple model places onset 1–60 minutes after exposure; onset may be
    after discharge; attribute it only within a supplied encounter.
    No event means no reaction generated in this model, not proof of tolerance.
    """
    rng = rng if rng is not None else Random()
    probability(reaction_probability)
    if not 1 <= resolution_minutes[0] <= resolution_minutes[1]:
        raise ValueError("Invalid reaction duration range")
    meds, allergens, manifestations = load_medications(), load_allergens(), load_allergic_manifestations()
    if encounter is not None and encounter.patient_id != patient.patient_id:
        raise ValueError("Encounter belongs to a different patient")
    if reaction_id is not None and reaction_id not in manifestations:
        raise ValueError("Unknown reaction manifestation")
    if any(a.patient_id != patient.patient_id for a in allergies + administrations):
        raise ValueError("Allergy or administration belongs to a different patient")
    if len({a.administration_id for a in administrations}) != len(administrations):
        raise ValueError("Duplicate administration ID")
    if len({a.allergen_id for a in allergies}) != len(allergies):
        raise ValueError("This baseline permits one susceptibility per allergen")
    results = []
    for admin in administrations:
        exposure = datetime.fromisoformat(admin.administered_at)
        ingredient = meds[admin.medication_id]["ingredient_id"]
        matching = [a for a in allergies
                    if allergens[a.allergen_id]["ingredient_id"] == ingredient
                    and active_at(a, exposure)]
        if not matching or rng.random() >= reaction_probability:
            continue
        allergy = matching[0]
        onset = exposure + timedelta(minutes=rng.randint(1, 60))
        encounter_id = None
        if (encounter is not None and admin.encounter_id == encounter.encounter_id
                and datetime.fromisoformat(encounter.admit_datetime) <= onset
                <= datetime.fromisoformat(encounter.discharge_datetime)):
            encounter_id = encounter.encounter_id
        results.append(AllergicReaction(
            new_id("REACT", rng), allergy.allergy_id, patient.patient_id,
            encounter_id, admin.administration_id, reaction_id or rng.choice(list(manifestations)),
            timestamp(onset), timestamp(onset + timedelta(minutes=rng.randint(*resolution_minutes))),
            rng.choice(["mild", "moderate", "severe"]),
        ))
    return sorted(results, key=lambda r: r.onset_at)
