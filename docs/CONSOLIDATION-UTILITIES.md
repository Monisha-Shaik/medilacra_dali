# Checkpoint B.4 — Utilities consolidation

Date: 2026-12-01. Base: 9726db7a9357f79311d504a07c3e82a6112febf0.
Branch: consolidation/utilities. Implementation: Radiant Control.
Merged in PR #11 at b2263c79859a4b9ceeec71e93d5b77ceb5d99a49. Owner local regression and bounded manual acceptance evidence recorded below.

Utilities observes the other three categories without generating, mutating or
restoring clinical datasets. The new Streamlit module is presentation only.
No new dependency, schema, clinical scenario, package format or persistence
layer was introduced.

| Work | Implementation |
| --- | --- |
| UT-001–004 | utilities_workspace.py, utilities.py, config/utilities_queries.json |
| UT-005–006 | reference_entities, terminology_catalog, filter_terminology |
| UT-007–009 | lineage_inventory, verify_lineage, inspect_archive, runtime_information |
| UT-010 | test_utilities.py, updated Streamlit tests, this handoff |

## SQL Viewer

Live DuckDB information_schema discovery includes tables, views, column types
and nullability in the current database catalog. Select a table and load a
fully quoted SELECT; or choose one of eight committed examples. Explicit
load buttons populate but never execute the editor. Run query invokes the
unchanged workbench.select_query function: single SELECT (including CTEs),
read-only connection, external access disabled, bounded returned rows.
The result cap is not a time/CPU/memory limit. This is a trusted local-user
tool, not a multi-tenant sandbox. Manually entered SQL receives no automatic
filters. Examples may include the active run ID as a quoted literal. Unavailable
examples identify missing tables or active context; no implicit schema creation.
Results are invalidated when SQL, limit or database changes. CSV query export
remains an analytical convenience, separate from portable dataset packages.

## Reference Data

Synthetic reference entities are loaded from current files or the original
persisted reality JSON. Terminology bindings are loaded from the current
catalog or the exact evidence stored with a selected clinical run. Both
sources default to active historical context if available and can be changed
without altering workflow selection. Filter terminology by system, role and
search text; catalog checksum and version provenance are visible. Terminology
release versions remain unpinned, and bindings are not externally revalidated.

## Inspection

Database and lineage lists all runs, friendly names, counts and parent links
using existing registries. Verification explicitly scopes to a selected run
and its ancestors. It uses original snapshot hashes, snapshot validators,
documentation export projection checks, and historical attachment evidence
validation. Reality export alone checks its JSON hash, not the typed SQL
projections; the new helper compares all raw typed table rows and generation
metadata to that JSON, normalizing SQL date/time/float types. It does not
verify derived SQL view definitions or sibling runs. Verification uses
multiple short read connections under the existing process-local lock;
not an atomic cross-connection snapshot against concurrent external writers.

Package Inspector recognizes four existing clinical/experiment ZIP types.
Bounded manifest discovery selects the existing authoritative validator.
No extraction, import, regeneration, mutation replay or new package format.
Reports distinguish verified checks from absent/not-applicable research
evidence. Integrity is not authenticity, clinical conformance or clinical
validity. Raw reality ZIP packaging remains deferred to horizontal review.

Runtime information separates installed distribution versions, Python
executable, Git revision/dirty status on disk, and running generator/engine
module versions and paths. Reports include local paths; review before
sharing. No credentials, environment dump or log collection. Git unavailable
is represented as unknown.

## Local validation

    conda activate dali
    cd ~/code/medilacra_dali
    git fetch origin
    git switch main
    git pull --ff-only
    python -m pytest -xq
    python -m streamlit run medi_lacra_app.py --server.address 127.0.0.1 --server.port 8502

Stop existing DALI Streamlit processes first. Use the B.3 restored database
(/tmp/dali_b3_restore_test.duckdb) if available; no need to regenerate.
Run Dataset inventory (1/1/1/2), Patient inventory (3 rows), load a discovered
table and edit SQL, verify the selected experiment lineage (3 checks), inspect
the original research ZIP (19 payload files) and its clinical-only ZIP
(2 payload files; source and audit not applicable). Confirm a nonexistent
DB path is not created by inspection. Review the runtime report.

Authoring runtime limitation: the available container cannot resolve GitHub
and lacks DuckDB and Streamlit, so the committed tests have not been run
here. Report exact owner test output at closeout. No claim of runtime success
from committed tests alone. Next horizontal review, then Checkpoint C.

## Owner acceptance — 2026-12-02

Automated run on clean main at `b2263c79859a4b9ceeec71e93d5b77ceb5d99a49`: Python 3.13.18, DuckDB 2.0.1, Streamlit 1.67.0, pandas 3.1.1, Faker 40.63.0, pytest 9.2.0, PyYAML 6.0.4. pip check: no broken requirements. Owner terminal: **91 passed in 67.46s**. The environment also contained an editable FHIR Engine installation; clean independent installation remains a separate B.5 check.

Manual run: runtime report shows clean on-disk revision `4f0cb1fedf5136c773698c73dbae4b431b290ce6`, generator and attachment engine v2, same Python/DuckDB/Streamlit/pandas versions, restored B.3 database. Owner screenshots and terminal results:

- SQL inventory 1 reality / 1 clinical / 1 experiment / 2 evidence manifests; patient inventory 3; discovered medication outcome columns; edited query returned 3 allergic, 3 nonallergic, 3 no-reaction outcomes.
- CREATE TABLE rejected with single-SELECT error. No independent post-rejection table inventory supplied.
- Historical reference entities and catalog provenance displayed; historical terminology catalog v0.2.0 shows 14 bindings and unpinned release warning. Manual filter and source-switch behavior not shown; covered in regression tests.
- Selected experiment lineage verified: 3 checks, 45 baseline records, 42 attached records, 6 changes. Clinical-only and research package inspection succeeded. Research: 19 payloads, 6 verified checks. Clinical-only: 2 payloads, 3 verified checks, 3 not applicable.
- Runtime diagnostics matched reported environment; nonexistent database remained absent after inspection.

Supplied four JSON reports were cross-checked. Clinical-only ZIP independently reopened: 5323 bytes, SHA-256 ec97063001ffb06cce86640aef1ac7342d7af3b1ca91f165ce3ce80cc8cb52c1; embedded manifest matches report; both payload sizes and hashes match; record counts and canonical attachment hash match. Clinical payload hash bf9f22662f9e70f2f536411e46d3a87787dbf58df7c4c5584cdfd72a21ce32ea matches the research report's inventory. Research archive itself was not supplied for this review; reported hash 1e79ae4435bf00f60966ee36a88ffc63410ebce527e79f8135273454c428ce9f matches the B.3 repeated-import export. Lineage identifiers and snapshot hashes correspond to the research manifest. No claim of independent historical execution replay.

Bounded B.4 acceptance recommended and recorded; no clinical validity claim. Reports contain local paths; no raw user environment dumps, local database or clinical archive committed. Timestamp request carried into B.5.
