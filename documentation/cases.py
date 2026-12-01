"""Deterministic case configuration helpers, not clinical inference."""
from .attachment import index_records, require


def mislabeled_reaction_config(baseline, reaction_id, ingredient):
    """Construct an explicit add_record configuration from a chosen recorded reaction.

    The caller chooses the asserted ingredient. No hidden reality is consulted.
    The result deliberately adds an unsupported allergy assertion for an experiment.
    """
    idx = index_records(baseline, "documentation_run_id")
    require(reaction_id in idx and idx[reaction_id][0] == "recorded_reactions",
            "Select a recorded reaction")
    reaction = idx[reaction_id][1]
    require(reaction.get("classification") == "nonallergic_reaction", "Select a nonallergic reaction")
    require(isinstance(ingredient, dict) and set(ingredient) == {"system", "code", "display"}
            and ingredient["system"] == "http://www.nlm.nih.gov/research/umls/rxnorm",
            "Select an RxNorm ingredient coding")
    record = {key: reaction[key] for key in
              ("patient_id", "encounter_id", "author_id", "recorded_at", "source_system_id")}
    record.update(substance=dict(ingredient), asserted_type="allergy", clinical_status="active",
                  verification_status="unconfirmed", onset_at=reaction["onset_at"], resolved_at=None,
                  reaction_details=[{"reaction_documentation_id": reaction_id,
                                     "manifestation": reaction["manifestation"],
                                     "severity": reaction["severity"]}],
                  information_source="patient_report" if reaction["information_source"] == "patient_report"
                  else "provider_observation")
    return {"schema_version": 1, "case_id": "mislabeled-nonallergic-reaction",
            "description": "Add an intentionally unsupported allergy assertion for a selected nonallergic reaction",
            "default_attachment": "include",
            "operations": [{"operation": "add_record", "entity": "recorded_allergies", "record": record}]}
