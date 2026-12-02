# Checkpoint B.4 — Utilities consolidation

Date: 2026-12-01. Base: 9726db7a9357f79311d504a07c3e82a6112febf0.
Branch: consolidation/utilities. Implementation: Radiant Control.
Owner authorized the proposed build; local acceptance and merge remain pending.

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
    git switch --track origin/consolidation/utilities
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
