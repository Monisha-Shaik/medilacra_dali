# DALI data dictionary — pre-FHIR boundary
2026-12-03 | Schema 1 reality; documentation schema 1 (v2) and 2 (v3).
Source: hl7_demo/models.py, documentation/models.py, generator, attachment and package contracts. Field groups below explain semantics; source dataclasses define exact fields/types.

## Reality — research only
| Entity | Identity and relationships | Meaning |
|---|---|---|
| patients | patient_id | Synthetic demographics and identity/contact context, not clinical assertions |
| encounters | encounter_id, patient_id; provider IDs and order identifiers | Visit context: admission/discharge, location/service, provider role and place of service |
| medications / allergens / reactions | medication_id / allergen_id / reaction_id; ingredient references | Local bounded reference catalog, not authoritative terminology |
| patient_allergies | allergy_id, patient_id, allergen_id | Modeled susceptibility, onset_at and optional resolved_at; not necessarily clinically known |
| medication_orders | order_id, patient_id, encounter_id, medication_id, ordering_provider_id | Prescription/order, ordered_at, dose, dose_unit, route, status; not proof of administration |
| medication_administrations | administration_id, order_id, patient_id, encounter_id, medication_id | Actual modeled exposure, administered_at, dose/unit/route, actor/provider |
| allergic_reactions | reaction_event_id, allergy_id, administration_id, patient_id, encounter_id | Actual modeled allergic event, manifestation reference, onset/resolution and event severity |
| medication_outcomes | outcome_id, administration_id, patient_id | Bounded observation_start_at/end_at, outcome_type; linked allergic reaction or separate nonallergic manifestation, onset/resolution/severity |
| generation | run_id, fixture/configuration and provenance | Research execution/source context, not clinical record |

## Documentation — available recorded assertions
Each record has its own documentation_id, patient_id, optional encounter_id, author_id, recorded_at, source_system_id. These identify a recorded assertion, not an underlying reality event. Historical labels may be encounter-independent. Timestamps are timezone-naive in current snapshots; D must choose/document conversion without silently asserting timezone knowledge.

| Entity | Additional fields | Meaning |
|---|---|---|
| recorded_allergies | substance, asserted_type, clinical_status, verification_status, onset_at, resolved_at, reaction_details, information_source | Label assertion. Onset/resolution are asserted dates, not inferred immunology. Nested details can remain independent of reaction records, with optional documentation link |
| recorded_allergies (v3 additions) | criticality, reaction_uncertainty | Recorded future-harm assessment vs event severity; explicit uncertainty text vs missing information |
| recorded_orders | medication, dose, dose_unit, route, ordered_at, status | Recorded order, not actual use |
| recorded_administrations | medication, dose, dose_unit, route, administered_at, administering_actor_type/id, order_documentation_id | Recorded use and optional order link |
| recorded_reactions | medication, manifestation, classification, onset_at, resolved_at, severity, information_source, reporter_id, administration_documentation_id | Independently recorded event assertion |
| recorded_outcomes | administration_documentation_id, observation_start_at/end_at, outcome_type, reaction_documentation_id, information_source, reporter_id | Bounded reported/recorded outcome; no_reaction is a positive assertion |
| clinical_notes | document_type, author_role, sections, text | Narrative derived from attached assertions, linked by documentation IDs; section labels do not create clinical facts |
| recorded_conditions (v3) | condition, clinical_status, verification_status, information_source | Independent coded clinical assertion at an encounter, not automatically derived from allergy |

Coding dictionaries are local system/code/display triples, not FHIR CodeableConcepts. Experiments can omit fields, replace fields, add/duplicate/remove records and retain explicit null or empty values. Missing outcome != no reaction; absent field != null != empty collection; absence in one record != absence across chart. CSV projections may collapse missing/null; JSON authoritative.

## Evidence and experimental identities
- Source snapshot hash and run ID identify reality; documentation run and hash bind source, generator/catalog/profile; attachment identity binds baseline, engine and exact config. Export timestamp/hash distinguish export events from dataset identity.
- Documentation evidence links assertions to source context and records assumptions; mutation evidence records operations and complete before/after changes, including derived narrative synchronization.
- Expected contents and verification reports are research-side, not clinical rules. No hidden facts or evaluation-only metadata in the downstream payload.
- Distinguish asserted allergy onset, modeled susceptibility onset, particular reaction onset and recording time. Criticality and severity are not interchangeable. Recorded status is not proof of clinical truth.
