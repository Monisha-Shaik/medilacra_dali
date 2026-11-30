"""Generate medication intent and actual exposure, not EHR representations."""
from datetime import datetime, timedelta
from random import Random

from .models import Patient, Encounter, PatientAllergy, MedicationOrder, MedicationAdministration
from .medication_reference import (
    load_medications, load_allergens, new_id, timestamp, probability, active_at,
)


def _encounter_period(patient: Patient, encounter: Encounter):
    if encounter.patient_id != patient.patient_id:
        raise ValueError("Encounter belongs to a different patient")
    start = datetime.fromisoformat(encounter.admit_datetime)
    end = datetime.fromisoformat(encounter.discharge_datetime)
    if start.date() < datetime.fromisoformat(patient.date_of_birth).date() or end <= start:
        raise ValueError("Invalid encounter period")
    return start, end


def gen_medication_orders(
    patient: Patient, encounter: Encounter, allergies: list[PatientAllergy],
    *, rng: Random | None = None, count: int | None = None,
    allergen_order_probability: float = 0.0, allow_repeat_medications: bool = False,
) -> list[MedicationOrder]:
    """Generate single-dose intents; default 0–3 attempts, unique products.

    The allergen probability is a simulation control using hidden susceptibility,
    NOT a model of clinician knowledge or clinical prescribing.
    """
    rng = rng if rng is not None else Random()
    probability(allergen_order_probability)
    start, end = _encounter_period(patient, encounter)
    if any(a.patient_id != patient.patient_id for a in allergies):
        raise ValueError("Allergy belongs to a different patient")
    meds, allergens = load_medications(), load_allergens()
    count = rng.randint(0, 3) if count is None else count
    if not isinstance(count, int) or count < 0:
        raise ValueError("Order count must be a nonnegative integer")
    orders = []
    used = set()
    # Reserve at least one second after the order for possible administration.
    last = int((end - start).total_seconds()) - 1
    if last < 0:
        raise ValueError("Encounter too short for medication generation")
    for _ in range(count):
        when = start + timedelta(seconds=rng.randint(0, last))
        active = {allergens[a.allergen_id]["ingredient_id"]
                  for a in allergies if active_at(a, when)}
        matching = [m for m in meds.values() if m["ingredient_id"] in active]
        other = [m for m in meds.values() if m["ingredient_id"] not in active]
        if matching and rng.random() < allergen_order_probability:
            pool = matching
        else:
            pool = other
        if not allow_repeat_medications:
            pool = [m for m in pool if m["medication_id"] not in used]
        if not pool:
            continue
        med = rng.choice(pool)
        used.add(med["medication_id"])
        orders.append(MedicationOrder(
            new_id("ORD", rng), patient.patient_id, encounter.encounter_id,
            med["medication_id"], encounter.ordering_provider_id,
            timestamp(when), float(med["strength"]), med["strength_unit"],
            med["route"], "active",
        ))
    return sorted(orders, key=lambda o: o.ordered_at)


def gen_medication_administrations(
    patient: Patient, encounter: Encounter, orders: list[MedicationOrder],
    *, rng: Random | None = None, administration_probability: float = 0.8,
    self_administration_probability: float = 0.1,
) -> list[MedicationAdministration]:
    """Generate at most one administration per single-dose order.

    A completed order is not administered again. Successful administration
    updates the supplied order's status to completed; other active orders remain
    active. The synthetic actor is either the encounter's attending provider
    or the patient (self-administration); no additional provider is fabricated.
    """
    rng = rng if rng is not None else Random()
    probability(administration_probability)
    probability(self_administration_probability)
    start, end = _encounter_period(patient, encounter)
    meds = load_medications()
    seen = set()
    for order in orders:
        if order.order_id in seen:
            raise ValueError("Duplicate order ID")
        seen.add(order.order_id)
        if (order.patient_id != patient.patient_id
                or order.encounter_id != encounter.encounter_id):
            raise ValueError("Order belongs to a different patient or encounter")
        if order.medication_id not in meds:
            raise ValueError("Unknown medication")
        if not start <= datetime.fromisoformat(order.ordered_at) <= end:
            raise ValueError("Order outside encounter")
    administrations = []
    for order in orders:
        if order.status != "active":
            continue
        ordered = datetime.fromisoformat(order.ordered_at)
        remaining = int((end - ordered).total_seconds())
        if remaining < 1 or rng.random() >= administration_probability:
            continue
        when = ordered + timedelta(seconds=rng.randint(1, min(1800, remaining)))
        self_administered = rng.random() < self_administration_probability
        if not self_administered and not encounter.attending_provider_id:
            raise ValueError("Encounter lacks attending provider for administration")
        administrations.append(MedicationAdministration(
            new_id("ADM", rng), patient.patient_id, encounter.encounter_id,
            order.order_id, order.medication_id, timestamp(when),
            order.dose, order.dose_unit, order.route,
            None if self_administered else encounter.attending_provider_id,
            "patient" if self_administered else "provider",
        ))
        order.status = "completed"
    return sorted(administrations, key=lambda a: a.administered_at)
