"""One bounded synthetic outcome per actual medication exposure."""
from datetime import datetime, timedelta
from random import Random

from .models import Patient, MedicationAdministration, AllergicReaction, MedicationOutcome
from .medication_reference import (
    load_nonallergic_manifestations, new_id, timestamp, probability,
)


def gen_medication_outcomes(
    patient: Patient, administrations: list[MedicationAdministration],
    reactions: list[AllergicReaction], *, rng: Random | None = None,
    nonallergic_probability: float = 0.1, observation_hours: int = 24,
    resolution_minutes: tuple[int, int] = (30, 240),
) -> list[MedicationOutcome]:
    """Classify outcomes, referencing rather than copying allergic reaction facts.

    Nonallergic probability is conditional on no generated allergic reaction.
    No reaction means none within the modeled window, not clinical proof of tolerance.
    """
    rng = rng if rng is not None else Random()
    probability(nonallergic_probability)
    if not 1 <= observation_hours or not 1 <= resolution_minutes[0] <= resolution_minutes[1]:
        raise ValueError("Invalid observation or resolution duration")
    admins = {a.administration_id: a for a in administrations}
    by_admin = {r.administration_id: r for r in reactions}
    if len(admins) != len(administrations) or len(by_admin) != len(reactions):
        raise ValueError("Duplicate administration or allergic outcome")
    for r in reactions:
        if r.patient_id != patient.patient_id or r.administration_id not in admins:
            raise ValueError("Unlinked allergic reaction")
    catalog = load_nonallergic_manifestations()
    results = []
    for a in administrations:
        if a.patient_id != patient.patient_id:
            raise ValueError("Administration belongs to a different patient")
        start = datetime.fromisoformat(a.administered_at)
        end = start + timedelta(hours=observation_hours)
        row = MedicationOutcome(
            new_id("OUT", rng), patient.patient_id, a.administration_id,
            timestamp(start), timestamp(end), "no_reaction",
        )
        if a.administration_id in by_admin:
            r = by_admin[a.administration_id]
            if not start < datetime.fromisoformat(r.onset_at) <= end:
                raise ValueError("Allergic reaction outside modeled observation period")
            row.outcome_type = "allergic_reaction"
            row.allergic_reaction_event_id = r.reaction_event_id
        elif rng.random() < nonallergic_probability:
            onset = start + timedelta(minutes=rng.randint(1, 60))
            row.outcome_type = "nonallergic_reaction"
            row.nonallergic_reaction_id = rng.choice(list(catalog))
            row.nonallergic_onset_at = timestamp(onset)
            row.nonallergic_resolved_at = timestamp(
                onset + timedelta(minutes=rng.randint(*resolution_minutes)))
            row.nonallergic_severity = "mild"
        results.append(row)
    return results
