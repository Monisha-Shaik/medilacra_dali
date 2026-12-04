# DALI — Build plan v0.3
Date: 2026-11-30. Scope decisions agreed following review of clinical collaborator's Drug Allergy Label Reconciliation plan (sections 4.1–4.5). This file is a planning register, not clinical validation.

## Scope
MVP stops at completed FHIR R4 4.0.1 transaction bundles and reproducible dataset handoff. Three existing medications, outpatient/emergency only, deterministic documentation and attachment. 100-patient delivery target after controlled cases pass. Drop C08 negative allergy evaluation and C10 relabeling for MVP; C11 prescription without administration optional fixture (supported by model). Defer inpatient, additional drug classes, complex diagnoses, laboratory tests and procedures, MedicationStatement, NCPDP/NDC, full terminology service, VSAC. Decisions about PIQI, CQL, SMART, CDS Hooks, assessment rules and application integration deferred until FHIR messages are complete. No claim of clinical safety, representativeness or clinical efficacy.

## Clinical scenario register
| ID | Scenario | Plan |
|---|---|---|
| C01 | Genuine drug allergy | Complete baseline |
| C02 | Nonallergic effect labeled allergy | Explicit add_record |
| C03 | Subsequent exposure without reaction | Explicit bounded observation, not proof of tolerance |
| C04 | Uncertain exposure outcome | Omit outcome documentation |
| C05 | Exposure before allergy onset | DALI-025 |
| C06 | Missing reaction/onset/verification | Attachment mutations |
| C07 | Unverified allergy | Documentation variation |
| C08 | Negative allergy evaluation | Dropped |
| C09 | Duplicate label | Attachment duplicate |
| C10 | Relabeling | Dropped |
| C11 | Prescription without administration | Optional controlled fixture |
| C12 | Severe hypersensitivity | Reaction severity and independent criticality |
| C13 | Controls | Accurate/no-allergy fixtures |

## Checkpoints
A — DALI-016–020: validated user run 40 tests passed, 45 documentation records, matching source/catalog/documentation hashes. PR #6 merged.
B — DALI-021–024: attachment, JSON configs, persistence, workbench. Built and exercised through consolidation. See DALI-021-024.md.

- B.1 Reality consolidation: PR #8 merged; owner reported 61 passing tests.
- B.2 Clinical Workflow consolidation: PR #9 merged; v2 documentation output verified by owner.
- B.3 Experiments consolidation: PR #10 owner-approved closeout; 80 tests passed in 46.37s at 789302e, targeted mutations, package restoration and repeated import demonstrated. See [validation ledger](CONSOLIDATION-EXPERIMENTS.md).
- B.4 Utilities consolidation: PR #11 merged; owner reported 91 tests passed in 67.46s at b2263c7; bounded manual acceptance and archive evidence recorded in [Utilities consolidation](CONSOLIDATION-UTILITIES.md).
- B.5 Horizontal review: bounded maintenance, dependency constraints/CI, report timestamps, and application-wide consistency review. See [B.5 maintenance](CONSOLIDATION-HORIZONTAL.md). Acceptance pending; then Checkpoint C.

C — DALI-025 pre-onset exposure; DALI-026 criticality/status variation and 3 ICD-10-CM codes; DALI-027 deterministic clinical fixtures; DALI-028 expected data contents (not expected clinical conclusions); DALI-029 scenario integrity and coverage. Proposed ICD-10-CM Z88.0 penicillin allergy status, Z88.6 analgesic allergy status, R11.0 nausea. Verify codes/bindings and generate independent documented assertions (not automatic clinical truth). Retain 14 original bindings plus these 3. No clinical diagnoses beyond these.
D — DALI-030 reuse inventory MediLacra/PIQITT; DALI-031 direct FHIR serializers; DALI-032 Practitioner/Organization/Location normalization; DALI-033 per-patient transactions; DALI-034 validation and mutation preservation; DALI-035 HAPI R4 import/retrieval. Target Patient, Encounter, AllergyIntolerance, Medication, MedicationRequest, MedicationAdministration, Observation, Condition, DocumentReference, Practitioner, Organization, Location. Validate required terminology and resource-specific constraints at implementation. Serialize attached clinical assertions only; use raw data for patient/encounter context without restoring withheld clinical facts. Explicitly identify mutations incompatible with FHIR requirements instead of silently repairing them. Review after first complete FHIR messages before decisions about subsequent research/application work.
E — DALI-036 controlled 100-patient configuration; DALI-037 export; DALI-038 separate experimental evidence; DALI-039 population integrity/reproducibility; DALI-040 dataset documentation/handoff. Cohort allocation not finalized. No assessment-engine dependencies.

## Evidence and decisions
Keep raw reality, documentation baseline, attachment variants and evaluation evidence immutable and independently inspectable. Separate truth links from clinical artifacts. One note per encounter, latest label summary, simulated reporter and authored timing; not a clinical chart lifecycle simulator. Terminology releases and licensing review remain outstanding. Validate each checkpoint locally before merge.

C.1 — DALI-025 implemented in PR #15, accepted/merged by owner. Independent CI 105 passed; four reality exports and three research packages reviewed, bounded acceptance (PR comment 7380889309). C.2 — DALI-026 implementation in review; see [C.2 ledger](CHECKPOINT-C2.md). C.3/C.4 pending.

C.2 — DALI-026 merged into main in PR #16 at c9611fc. Owner regression 118 passed; independent CI passed; bounded manual acceptance and restore success recorded in PR. C.3 — DALI-027–028 implemented in review; [C.3 ledger](CHECKPOINT-C3.md). Clinical UAT delegated to collaborator, not an engineering regression gate. C.4 pending.

C.3 — DALI-027–028 merged into main in PR #17 at 2ee4867. Independent CI: 155 passed; local and CI corpus: 27 cases / 614 assertions / 54 exports. Owner smoke accepted; representative archive checked. C.4 — DALI-029 implemented in review, see [C.4 ledger](CHECKPOINT-C4.md), [Checkpoint C closeout](CHECKPOINT-C-CLOSEOUT.md) and separate [clinical validation options](NISHA-VALIDATION-OPTIONS.md). C.4 runtime acceptance pending. Clinical validation remains independent of engineering acceptance.
