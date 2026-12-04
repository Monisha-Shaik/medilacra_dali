# Checkpoint C — pre-FHIR research instrument closeout
2026-12-03 | C.4 candidate; final engineering acceptance pending CI.

| Checkpoint | Evidence at accepted revision |
|---|---|
| C.1 / DALI-025 | PR #15; 105 regression tests; controlled R01–R08 histories; four raw snapshots and three archives reviewed |
| C.2 / DALI-026 | PR #16; 118 tests, independent CI and bounded owner manual acceptance; v2/v3, conditions, status, uncertainty and criticality; restoration owner confirmed |
| C.3 / DALI-027–028 | PR #17; 155 tests, independent CI and local 27 cases / 614 assertions / 54 exports; representative archive reviewed and owner smoke passed |
| C.4 / DALI-029 | Candidate: scenario-first navigation, artifact preflight and two-pass restoration. Actual report from CI; no pass asserted before execution |

Contracts: [scenario register](CLINICAL-SCENARIO-REGISTER.md), [data dictionary](DATA-DICTIONARY.md), [C.4 ledger](CHECKPOINT-C4.md). [Clinical validation options](NISHA-VALIDATION-OPTIONS.md) independent of engineering closeout.

## Checkpoint D boundary (not implementation)
Inputs: versioned attached clinical assertions plus a deliberately scoped patient/encounter/provider/location identity context. Do not use hidden reality, raw reaction events, evaluation evidence or a baseline to restore unavailable clinical facts. Context is not permission to enrich clinical assertions. Reuse inventory MediLacra/PIQITT before direct serialization.
Outputs: per-patient FHIR R4 4.0.1 transaction bundles and a separate representation report tying source assertion/field identities to resource/element identities, omitted/unrepresentable facts, constraints and validation results. Preserve omissions, contradictions, bounded outcomes and distinctions between null/empty/absent where feasible. Report intentional defects incompatible with required elements or terminology; do not silently repair. Assess resource validity separately from preservation of meaning and server import/retrieval.
Scope remains the committed DALI-030–035 targets in BUILD-PLAN. No new clinical assessment rules, PIQI/CQL, FHIR implementation or clinical sign-off here.
Limitations: fixed outpatient histories, three medications, bounded terminology releases; C08/C10 deferred; clinical suitability unreviewed; fixture labels reveal conditions, clinical-only exports not blinded; full population reproducibility and 100-patient delivery at E. Existing hashes establish content integrity, not authenticity or clinical truth.
