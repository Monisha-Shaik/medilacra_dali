"""Independent documentation identities and typed record grains.

Coding dictionaries are local system/code/display triples, not FHIR objects.
All timestamps follow the source snapshot's timezone-naive convention.
"""
from dataclasses import dataclass


@dataclass
class Recorded:
    documentation_id: str
    patient_id: str
    encounter_id: str | None
    author_id: str
    recorded_at: str
    source_system_id: str


@dataclass
class RecordedAllergy(Recorded):
    substance: dict
    asserted_type: str
    clinical_status: str
    verification_status: str
    onset_at: str
    resolved_at: str | None
    reaction_details: list[dict]
    information_source: str


@dataclass
class RecordedOrder(Recorded):
    medication: dict
    dose: float
    dose_unit: dict
    route: str
    ordered_at: str
    status: str


@dataclass
class RecordedAdministration(Recorded):
    medication: dict
    dose: float
    dose_unit: dict
    route: str
    administered_at: str
    administering_actor_type: str
    administering_actor_id: str
    order_documentation_id: str | None


@dataclass
class RecordedReaction(Recorded):
    medication: dict
    manifestation: dict
    classification: str
    onset_at: str
    resolved_at: str | None
    severity: str
    information_source: str
    reporter_id: str
    administration_documentation_id: str


@dataclass
class RecordedOutcome(Recorded):
    administration_documentation_id: str
    observation_start_at: str
    observation_end_at: str
    outcome_type: str
    reaction_documentation_id: str | None
    information_source: str
    reporter_id: str


@dataclass
class ClinicalNote(Recorded):
    document_type: dict
    author_role: str
    sections: list[dict]
    text: str


@dataclass
class RecordedAllergyV3(RecordedAllergy):
    criticality: str | None = None
    reaction_uncertainty: str | None = None


@dataclass
class RecordedCondition(Recorded):
    condition: dict
    clinical_status: str
    verification_status: str
    information_source: str
