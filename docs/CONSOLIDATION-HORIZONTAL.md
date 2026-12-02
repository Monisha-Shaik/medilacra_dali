# B.5 — Bounded horizontal maintenance
Date: 2026-12-02. Base: 4f0cb1fedf5136c773698c73dbae4b431b290ce6. Implementation: Radiant Control. Status: automated acceptance passed; targeted manual checks and owner merge pending.

The intent is to close consolidation, not introduce a generic framework. Red Star's static architecture review found no architectural showstopper. Preserve reality, documentation, attachment and research evidence boundaries.

| Work | Disposition |
|---|---|
| HR-001 | B.4 owner regression and manual evidence recorded in Utilities closeout |
| HR-002 | Six direct dependency constraints; not a transitive lock |
| HR-003 | One Linux regression workflow, Python 3.13.18, pip check/freeze and pytest |
| HR-004 | README/usage already rewritten; installation uses constraints |
| HR-005 | Narrow verification labels to stored audit consistency; no historical replay |
| HR-006 | SQL query lock and process recovery documented |
| HR-007 | Move Streamlit experiment package controls to experiment workspace; unchanged core package contract |
| HR-008 | Targeted convention review, retain bounded existing patterns |
| HR-009 | Build plan and closeout updated |
| HR-010 | UTC report timestamps and filenames derived from same report observation |

## Horizontal decisions
- Keep raw reality JSON and existing four ZIP types; existing shared inventory, canonical JSON and manifest helpers already serve package validation. No package schema or manifest change. Do not change historical package bytes or identity conventions.
- Keep per-layer registry modules; small duplication does not justify a generic repository. Retain existing context modules and active-selection semantics.
- Retain existing utils/log_utils.py JSON formatter and plain logs; no new logging framework. Runtime logs, evidence and provenance stay distinct.
- Keep connection/persistence semantics and documented limitations. No separate SQL execution infrastructure.
- Clinical-only names may disclose the experiment condition; use neutral names for blinded delivery. No claim of access isolation.
- Runtime reports use observed_at; verification reports use verified_at at completion (including failed attempts). Filenames include UTC microseconds for stable repeat downloads of the same stored result. Runtime observation is refreshed on rendering; a fresh observation may have a new time. No change to clinical content or canonical evidence.
- Dependency constraints capture only declared direct dependencies. The original owner environment contained other software; CI establishes independent installation only if it passes.

## Acceptance
Review diff, then in a clean environment install using constraints and run pip check and pytest -xq. Check workflow status. Exercise experiment export/import (same controls and format), verify a research and clinical-only package, verify lineage, download each report twice without reverifying, confirm same timestamp in filename and JSON. Verify again and check new timestamp; malformed package should yield a timestamped failed report. Runtime observed_at and filename should agree for a given observation. Review no unexpected database writes and repeat B.3 restoration as desired. No new clinical features.

## Automated acceptance — 2026-12-02

Tested implementation: `9532225eaa0643710a244135c52f61e1c9f61470`.

Owner local execution on the B.5 branch in the existing dali Conda environment:
- Constrained installation: declared requirements already satisfied.
- pip check: no broken requirements found.
- pytest -xq: **92 passed in 77.41s (0:01:17)**.

Independent GitHub Actions evidence at the same implementation revision:
- [Regression run 46930774348](https://github.com/natosit-dev/medilacra_dali/actions/runs/46930774348): success.
- [Regression run 46928178447](https://github.com/natosit-dev/medilacra_dali/actions/runs/46928178447): success.

Both pytest jobs report success for checkout, setup-python, Python version, constrained installation, pip check, pip freeze and pytest. This establishes successful independent runner installation and regression execution; exact CI test counts and transitive package versions were not extracted from logs. Constraints are not a complete lockfile.

### Remaining acceptance

Manual repeat-download timestamp stability, failed-report timestamp behavior, runtime filename correspondence and experiment package export/import UI smoke checks have not been reported for B.5. Automated regression is passing, but do not represent the unperformed manual checks as completed. No known new blocker; owner may explicitly accept the remaining scope or perform the targeted checks. This closeout update is documentation-only; it does not change the tested implementation. PR #14 remains for owner review and merge.

Next: Checkpoint C (DALI-025–029), then D (FHIR). No clinical scope expansion authorized by this record.

