# Checkpoint B.3 — Experiments consolidation

Date: 2026-12-01. Base: 40f173a1d63c8dbec3690299ff5a53a41a30388d.
Branch: consolidation/experiments. Implementation: Radiant Control. Status: validated within the bounded checkpoint scope; owner approved closeout.

## Architecture

Reality → clinical documentation → attachment. The upstream objects are immutable.
The experiment registry stores display names separately in dali_experiment.dataset_names.
The existing attachment engine remains the only mutation executor. No new clinical
inference, FHIR, scoring, probabilities, compound selector UI or scenario was added.

| Work | Implementation |
| --- | --- |
| EXP-001–002 | experiment_context.py, experiment_registry.py |
| EXP-003–006 | documentation/experiments.py, attachment.py, experiment_workspace.py |
| EXP-007–008 | shared chart_ui.py and manifest-based structured differences |
| EXP-009–010 | experiment_packages.py, experiment_evidence.py, restore_attachment |
| EXP-011 | test_experiments.py and updated Streamlit navigation tests |

## Configure and approve

Control is immediately previewable. Selecting a preset immediately replaces the draft.
The committed exercise fixtures are unchanged. Manual operations are collapsed by default and support scalar
field equality, typed replacement, and ordered add/edit/remove/move actions.
The guided unsupported-allergy builder uses recorded nonallergic reactions.
Advanced JSON handles existing complex selectors and arbitrary structured additions.

Preview runs the existing engine on a copy to establish counts in execution order,
then runs the approved configuration strictly a second time. This preserves the
existing config-hash-derived identities and verifies the final variant. Zero
matches block approval. Selectors referencing provisional IDs of newly added
records can fail strict replay: those IDs depend on the final configuration.
Manual selector choices come from source records; use advanced JSON for values
introduced by earlier operations. This is a deliberate bounded UI limitation.

Approval checks the source and proposed hashes, and compares exact replay against
the reviewed snapshot and evidence before persistence. Names are not included in
identity or checksums. Existing name metadata is not overwritten by reimport.

## Compare and package

Compare uses the union of recorded patient IDs and the same clinical history
renderer for both columns, without raw reality context. Structured changes
are taken from mutation evidence. Research exports contain baseline and attached
JSON, configuration, reality, two six-table CSV sets, both evidence manifests,
README and inventory with byte hashes. Clinical-only contains only attached JSON,
README and a clinical manifest.

Historical restoration validates stored snapshot identities, references, lineage,
configuration checksum, differences and ordered audit chain; it does not replay
current note templates. This checks integrity, not authenticity. Import checks
all existing run collisions before writes. Existing persistence APIs use separate
transactions; an unexpected storage failure can leave valid upstream datasets
persisted, consistent with Clinical Workflow import behavior.

## Local validation and handoff

From the branch, in the established DALI environment:

    python -m pip install -r requirements-ui.txt
    python -m pytest -q
    python -m streamlit run medi_lacra_app.py

Smoke: generate reality and baseline, open Experiments → Configure, preview and
apply Control; load Missing outcome and preview 3 removals / 3 derived note
changes for the controlled 3-patient population; apply, compare, rename, export,
restore into a new local database; change source and check active selection.
Check manual editing/reordering and zero-match rejection.

At initial implementation, runtime verification was pending because the authoring
environment could not clone the repository. Owner runtime evidence is recorded
in the final validation section below.


## UX revision — 2026-12-01

Local owner experiments demonstrated complete exclusion (45 → 0) and missing
reaction details (45 → 45, four changed records). The first was unintended:
preset selection and loaded configuration were separate states. The revision
removes the load step, makes the information changes visible in plain language,
and puts the inclusion/exclusion policy in advanced JSON. Manual edits become
Custom; preset-derived names update automatically unless edited by the user.
An empty variant requires a separate confirmation. Comparison sorts changed
patients first, shows stored configuration and changed fields outside the
clinical chart, and uses vertical allergy cards in the narrow comparison
columns. Narrative changes are counted there and fully inspectable in Structured
differences. No engine, package, schema, or fixture changes in this revision.

Additional regression tests cover immediate preset selection, invalidation,
automatic names, missing-reaction and missing-outcome counts, and the
zero-record approval guard. Owner runtime validation is recorded below.


## Final validation and closeout — 2026-12-01

Owner-approved closure of PR #10. Tested source: `789302e82d79ab9b8bcce5d0a983c0f2e3c07782`.
Owner terminal output (WSL2, dali environment; clean git status):

    git status --short
    git rev-parse --short HEAD
    python -m pytest -xq
    789302e
    ................................................................................ [100%]
    80 passed in 46.37s

Runtime evidence from owner UI screenshots and supplied research archives:

| Experiment | Baseline | Attached | Changed | Observed behavior |
| --- | ---: | ---: | ---: | --- |
| Complete exclusion (original unintended control configuration) | 45 | 0 | 45 | Default exclusion, zero explicit operations |
| Missing reaction | 45 | 45 | 4 | One omitted allergy field, three synchronized notes |
| Conflicting code | 45 | 45 | 4 | One replaced coding field, three synchronized notes |
| Missing outcome | 45 | 42 | 6 | Three omitted outcomes, three synchronized notes |

RC independently reopened all six supplied archives at closeout, verified the
19 manifest-listed payload sizes and SHA-256 hashes in each, and reconstructed
record differences from baseline and attached JSON: all matched stored evidence.

### Portable experiment round trip

Original export, first restoration re-export, and repeated-import re-export of
Missing outcome preserve all 19 payloads byte-for-byte. The only difference in
the extracted manifest is exported_at. The ZIP archive bytes themselves differ.

- Reality: dca2c455-d735-47a8-a40f-b003a391c22b
- Documentation: e6fafc30-941d-5e89-9591-99ad6a514625
- Experiment: b1aeec27-aa6f-5d46-b2d9-bd2a511a8d7c
- Original ZIP SHA-256: ba1306f329dfde361a5d9766211294fa73287aabd48a811d09852666b02eb91f
- First restoration ZIP SHA-256: 504284eebad4c532fa6b9b710ee879a4340faae46c35de1ab85196e5effe7bb2
- Repeated import ZIP SHA-256: 1e79ae4435bf00f60966ee36a88ffc63410ebce527e79f8135273454c428ce9f

Owner SQL Viewer screenshot after repeated import into
/tmp/dali_b3_restore_test.duckdb:

    Reality             1
    Clinical            1
    Experiment          1
    Evidence manifests  2

This corroborates the automated restoration/idempotency tests. The revised
comparison UI and selected preset names were observed in owner screenshots.
No claim of exhaustive manual testing of every preset or every possible
operation sequence. Local-name preservation on reimport is covered by automated
tests; a separate manual rename/reimport test was not supplied. Historical
renderer compatibility is tested with simulated historical evidence, not an
actual old release archive. The bounded limitations above remain.

Closeout is documentation-only after the tested revision; no runtime changes.
Next: discuss B.4 Utilities consolidation, then horizontal application review
(including common package conventions and narrow encounter tables) before
Checkpoint C. No FHIR or clinical feature work authorized by this closure.
