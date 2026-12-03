# C.2 — Independent clinical assertions (DALI-026)
Date: 2026-12-03. Author: Radiant Control. Owner authorized build; runtime acceptance pending.

## Git baseline
PR #15 was merged into consolidation/b5-maintenance at abb7e8d, after #14 went to main (297cbb1). C.2 first commit has both parents and the accepted C.1 tree, so the PR to main includes the already accepted five C.1 files. Do not merge a separate C.1 branch on top without checking ancestry.

## Design and implementation
- Generator v2 and catalog v0.2.0 remain default API/CLI behavior and preserve old IDs, snapshot shape and CSV headers; no in-place migration. Explicit v3 uses schema 2, seven record types, v0.3.0 catalog, profile checksum and distinct run identities. Workbench defaults to v3 for controlled realities, v2 for ordinary populations. Unconfigured v3 adds no new condition or criticality assertions.
- Version 3 reuses v2 projection and rekeys documentation identities and references. Controlled profile JSON explicitly specifies label criticality, clinical/verification status, type, source and optional uncertainty; independent conditions by encounter. No automatic diagnoses or delabeling. Profiles scoped to named one-patient reality; alternate inactive/resolved/intolerance label profiles are intentionally asserted examples, not modeled resolution. No claim of clinician confirmation from hidden truth.
- Criticality low/high/unable-to-assess independent of reaction severity. Reaction uncertainty is explicit text; absent details do not imply uncertainty. Independent reaction documentation can remain available despite an uncertain label. Reaction details and explicit uncertainty are rendered from available records only.
- Conditions are separate encounter-authored assertions. Provenance is encounter context, not proof of diagnosis. Code choices are explicit profile input, not computed from allergies. New record can be independently omitted or changed with attachment operations. Third note section is a local uncoded title to avoid adding an eighteenth terminology binding.
- 17 bindings: 14 previous unchanged, plus Z88.0, Z88.6 and R11.0. Verified descriptions against CMS FY2026 v43.0 listings (P1018, P0540); system URI per HL7 R4 naming systems. This is a pinned reference-list version, not validation of historical billing applicability or a complete ICD distribution. Other terminology releases remain unpinned. No external service or new dependency.
- Schema-aware persistence, attachment engine v3 for schema 2, research/clinical package inventory and CSV header validation; v1/v2 historical evidence still handled by prior shape and version. Package outer manifest remains v1. Current diagnostics report legacy default and supported versions. No SQL migration; existing JSON record grain.
- Clinical review shows independent conditions and label criticality/uncertainty. Reference inspector can inspect local v2/v3 catalog or historical embedded catalog.
- C.1 fixture names/email leak fixture identity; carry forward neutralization before blinded delivery. No FHIR, PIQI, CQL, negative evaluations or relabeling.

## Acceptance
```bash
python -m pytest -xq tests/test_extended_documentation.py
python -m pytest -xq
python -m documentation.persist --db /tmp/dali-c1.duckdb generate 96e9b7e6-33b8-53b5-ac50-5155f62655ea --version 3 --profile R04
```
In Clinical Workflow select existing R04 reality, v3 and profile R04; verify old v2 still selectable; v3 adds one Z88.0 condition to the 14-record v2 baseline. Earliest note lacks future label/condition. R06: severe bronchospasm/high criticality; R08: same moderate severity but independent high/low criticality and two coded conditions; R02: R11.0 without allergy label. R01 alternate unknown status profile; verify independent reaction remains visible. Experiment omit condition, verify notes synchronize and label survives. Export research and clinical-only, restore research to scratch DB, inspect old v2 archive as well. CI and owner manual acceptance pending; no claim of clinical correctness.

Next C.3: explicit scenario configs and independent expected contents; C.4 integrated validation.

## Regression correction — 2026-12-03
Owner local regression at 342c190 stopped at test_catalog_provenance: 109 passed, 1 failed. The default v2 terminology inspector accidentally passed an explicit None to Terminology, breaking the existing zero-argument test substitute. Restore Terminology() for v2 and pass the explicit catalog only for v3. Existing test unchanged. Full regression required on corrected head.
