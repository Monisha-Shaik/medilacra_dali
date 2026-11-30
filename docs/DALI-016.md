# DALI-016 — Clinical documentation design exploration
2026-11-30. Draft for clinical collaborator review; no generator or database changes.

## Boundary
Raw reality contains patient, encounter, susceptibility, order, administration, reaction and exposure outcome facts. Clinical documentation is an assertion about reality, not a second name for reality. The same reality may support different recorded charts. An observer must not have access to hidden susceptibility or an unobserved outcome just because the generator does. Keep experimental truth links in a restricted evaluation manifest rather than in the clinical record consumed by the future assessment application.

## Proposed first documentation objects
- ClinicalDocument: document_id, patient_id, encounter_id (nullable), author_id, author_role, source_system_id, document_type, authored_at, text. Optional sections with LOINC codes.
- RecordedAllergy: label_id, patient_id, asserted substance (text and optional code), asserted type, clinical status, verification status, recorded_at, recorded_by, source/document link, optional asserted onset, manifestation and severity. A label can exist without an underlying allergy. Status of a reaction episode is not status of susceptibility.
- RecordedMedicationOrder and RecordedMedicationAdministration: separate projections of the existing events, preserving the distinction between intended and actual exposure, event time and recording time. Do not infer administration from an order.
- RecordedReaction: asserted medication/manifestation, event time (possibly unknown), reporter/observer, recorded time, source and supporting evidence links. A report of a manifestation is not proof of immunological mechanism.
- RecordedExposureOutcome: distinguish explicit reported/observed no reaction over a stated interval, a recorded reaction, and unavailable outcome information. No record is not a negative observation.

These are proposed grains, not approved schemas. Begin with structured records plus short template-based notes generated from the recorded facts. Avoid generating a note directly from hidden reality. Introduce pharmacist review/disposition only after the evidence-bearing documentation exists; a recommendation is not an authorized label correction.

## Initial cases
Use the same underlying run and patient for variants: accurately observed/recorded control; missing reaction detail; order without administration evidence; administration with missing outcome; explicitly reported uneventful exposure; nonallergic nausea entered as allergy; delayed patient-reported reaction; copied-forward or contradictory labels. Include a no-allergy patient with an incorrect label. A subsequent no-reaction exposure never automatically changes susceptibility or the label. Missing clinical data must not change the raw reality.

## Terminology
[ref/documentation_terminology.json](../ref/documentation_terminology.json) contains 19 narrowly scoped bindings: eight LOINC document/section/observation concepts, three RxNorm ingredients and three clinical drugs, four SNOMED CT manifestations, and UCUM mg. It preserves local identity and records a source for each mapping. Codes are strings; release versions remain null until pinned and validated against a specific terminology release. Source links are evidence of the named concepts, not validation against a particular FHIR profile or full terminology release. Check applicable terminology licensing before wider distribution. No bulk vocabularies imported.

LOINC identifies what type of document, section or reported observation is recorded; RxNorm identifies substance/product; SNOMED CT identifies manifestation; UCUM identifies the unit. Do not use LOINC section codes as individual drug or reaction codes. Nausea is a manifestation, not a terminology-level declaration of nonallergic mechanism.

NCPDP SCRIPT and External Code List become relevant for pharmacy evidence (prescriptions, dispensing, medication history, DUR where needed). Exact transaction fields, version, qualifiers and licensed code access are unresolved. No invented NCPDP identifiers or package-level NDC mappings. A dispense or claim is not proof of administration.

## Decisions for clinical review
Who learns of a post-discharge reaction, how and when? What should be recorded as a patient report versus provider observation? Which labels and status transitions are clinically appropriate? What evidence is sufficient to recommend clarification, correction or further assessment? Which pharmacist actions are recommendations versus authorized record updates?

## Next implementation (not yet authorized)
Agree minimum fields and initial documentation cases; implement clean recorded projections and explicit report/observation provenance; persist separately from raw reality; add controlled documentation variants; only then map to FHIR and assess PIQI. No automatic delabeling or clinical inference in the generator.
