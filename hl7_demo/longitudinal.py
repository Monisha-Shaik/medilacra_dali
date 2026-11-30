"""Generate a patient's dated encounter history with stable patient identity."""
from datetime import datetime, timedelta
from random import Random

from .generators import gen_encounter
from .models import Patient, Encounter


def gen_encounter_history(
    patient: Patient, *, count: int, history_days: int, as_of: datetime,
    observation_hours: int, max_resolution_minutes: int, profile: dict,
    rng: Random,
) -> list[Encounter]:
    if count < 1 or history_days < 1 or as_of.tzinfo is not None:
        raise ValueError("Require positive counts and a timezone-naive as_of")
    # Reserve the inherited maximum encounter duration and follow-up window.
    # A reaction can begin an hour after administration and resolve later.
    followup = max(observation_hours, 1 + max_resolution_minutes / 60)
    latest = as_of - timedelta(hours=6 + followup)
    birth = datetime.fromisoformat(patient.date_of_birth)
    earliest = max(birth + timedelta(days=1), as_of - timedelta(days=history_days))
    if count == 1:
        earliest = max(earliest, latest - timedelta(days=14))
    available = int((latest - earliest).total_seconds())
    gap = int(timedelta(hours=6 + followup).total_seconds()) + 1
    if available < (count - 1) * gap or available < 0:
        raise ValueError("History window too short for non-overlapping encounters and outcomes")
    # Sample sorted points from the remaining time after reserving inter-visit gaps.
    slack = available - (count - 1) * gap
    offsets = sorted(rng.randint(0, slack) for _ in range(count))
    return [
        gen_encounter(patient.patient_id, profile=profile,
                      admit_at=earliest + timedelta(seconds=offset + i * gap))
        for i, offset in enumerate(offsets)
    ]
