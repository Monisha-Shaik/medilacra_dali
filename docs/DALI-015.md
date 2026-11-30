# DALI-015 — Local Streamlit workbench

## Baseline
User supplied successful pytest output for b3b72dc: 30 passed in 2.69s, 316 inherited UTC logging warnings. PR #2 merged to main at c28ff939; PR #3 merged to feature/longitudinal-reality at 315382ef after PR #2, leaving main without persistence. Workbench branch starts from 315382ef; its PR targets main and promotes already-reviewed persistence too. No direct main mutation.

## Implementation
Reuse the upstream medi_lacra_app.py entrypoint naming, wide layout, sidebar controls, dataframes, CSV downloads, and tabular entity inspection from pages/2_Generate_and_Persist.py at MediLacra 9a55f0f. Adapt rather than copy unrelated HL7, SDOH, credentials, or IRIS dependencies. One app with sidebar navigation. All core APIs remain callable without Streamlit.

- Generate Reality: form, editable JSON generation settings, seed and cutoff, persist via existing transaction API, import existing snapshot, count summary and JSON download.
- Reality Explorer: run/patient/encounter selection, underlying susceptibility, exposure history, orders/admins/reactions/outcomes. Reactions after discharge joined via originating administration.
- SQL Viewer: local read-only SELECT (single statement), external access disabled, bounded returned rows, CSV. Not a multi-user SQL sandbox; queries can still consume compute.
- Reference Data: current catalog or persisted run catalog.
- Generation Runs: provenance, counts, checksum-verified original JSON export.
- Separate housekeeping commit replaces deprecated utcnow without changing log timestamp format.

## Decisions
Optional requirements-ui.txt keeps Streamlit out of core install. Default controls show a controlled three-patient/three-visit exercise; configuration text is passed in memory to the existing validator. The explicit encounters control overrides the JSON field. UI uses default DB path from utils/db.py; users can select existing output/dali.duckdb. 10,000 encounter cap is a UI-only guard, not a generator limit. No new schema, clinical model, label generation, FHIR or PIQI. Local single-user launch bound to loopback; do not expose without a separate access/security design.

## Validation
Four additional tests (two read-side helper tests, two optional Streamlit AppTest tests). Expected 34 passed with UI dependencies; 32 passed and one skipped module without Streamlit. Neither DuckDB nor Streamlit is installed in the author execution environment; runtime validation pending. User should run pytest, generate a controlled exercise, inspect all five pages, and verify existing JSON import/export. No claim of rendered UI verification.
