# C.4 — Integrated instrument validation (DALI-029)
2026-12-03 | Base 2ee4867 | Engineering review pending runtime evidence.

## Scope and decisions
- Add Experiments / Scenarios: all 27 current definitions, family filter, saved execution counts and explicit selection. Resolve by immutable lineage and matching exact configuration/profile, not display name. Verify on demand; availability alone is not a validation result. Existing Configure/Compare/Datasets retained. No generation on selection.
- Wrong-importer guidance from bounded manifest preflight; full strict package inspection still required before writing. Wrong format is not a corruption diagnosis.
- Fix the known legacy double punctuation in chart presentation only. Canonical v3 text, hashes, structured data and exports unchanged; raw/export punctuation remains. No renderer version or historical migration.
- Unchanged expectation with nonempty selector must match at least one baseline record. Empty whole-table comparisons remain meaningful and supported. Existing 614 assertions unchanged.
- New validate_corpus CLI audits completed evidence without invoking generation. Exact case/file inventories, sidecar contract and summary reconciliation, export byte hashes, canonical package validators, clinical-only equality, shared identities, re-evaluation of each saved report. Preflight all 27 before database writes. Restore to fresh DB; compare full content and stored report for every case; repeat with no new inserts; verify identity inventory after both passes. Writes are existing per-layer transactions, not all-or-nothing corpus transaction; failure report and partial restore DB may remain. Report is outside source evidence. Same current register required; no claim of compatibility with arbitrary older scenario registers.
- CI preserves both corpus and standalone validation report. No fabricated result committed: report is produced by actual execution. Unit tests exercise artifact rejection, selector behavior, importer guidance and cross-lineage navigation. Full-corpus restore runs in CI after pytest.
- Data dictionary and Checkpoint D input/output boundary; scenario register generated from JSON and tested for drift.
- Nisha's validation options are a separate discussion document; interactive UAT is optional, no clinical sign-off required for C.4 engineering merge. Do not imply clinical suitability or blinded delivery. No new clinical cases, dependencies, data models, FHIR, PIQI or CQL.

## Execute
```bash
python -m documentation.scenarios run-all --db /tmp/dali-c4.duckdb --out /tmp/dali-c4-evidence
python -m documentation.validate_corpus --source /tmp/dali-c4-evidence --restore-db /tmp/dali-c4-restore.duckdb --out /tmp/dali-c4-validation.json
```
Use fresh paths. A prior C.3 corpus with the identical register and contracts may also be verified; no regeneration required solely for navigation. Expected: 27 cases, 614 assertions, 54 packages, 8 reality / 9 documentation / 27 experiment identities; two restore passes. These are targets until runtime verified. Report verifies engineering integrity, not authenticity or clinical interpretation.

## Owner smoke
On existing C.3 database, open Experiments / Scenarios, choose C06.09, Verify saved scenario, Open associated comparison. Choose C04 through catalog to confirm cross-reality navigation. Review CI report; no repeat of all manual tests. Clinical feedback can be gathered concurrently or later.

## Remaining limitations
Fixture identities remain visible; clinical-only is not blinded. Canonical historical punctuation retained. Existing raw identity includes source provenance; not cross-version byte reproducibility. Bounded terminology catalog and clinical suitability unresolved. D must report representational loss/incompatibility rather than silently repair intentionally defective data.
