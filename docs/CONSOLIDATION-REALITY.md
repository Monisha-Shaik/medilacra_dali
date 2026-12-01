# Checkpoint B.1 — Reality consolidation
2026-12-01. Base: merged PR #7, 4f515be. User reported 57 tests passed in 6.32s. Review one category at a time; no clinical/FHIR expansion in consolidation.

## Agreed design
Four top-level categories: Reality, Documentation, Experiments, Utilities. Reality has Generate, Explore, Datasets. Existing other workflows remain reachable (Documentation Generator; Attachment Lab/Record Comparison; SQL Viewer/Reference Data). Their redesign and shared documentation/attachment selection remain separate future category PRs, based on reviewed main, to avoid overlapping changes to the shell.

- Generate: default 3 patients, 3 encounters, controlled exercise, existing config defaults, medication/allergy seed 43, today's cutoff. Manual typed inputs and advanced JSON are alternative editors of the same generation configuration. Common count/mode/seed/cutoff remain outside config JSON. Controlled mode hides overridden inputs. Preview expected counts, not a new simulation. Reset defaults. No new generation parameters.
- Explore: active reality, population counts and outcome distribution, patient inventory, longitudinal exposure cards, and original detailed tables/CSV exports. No allergy-label assertions or documentation data mixed into raw reality. Reuse exposure_history and existing encounter attribution.
- Datasets: persisted registry with friendly names, count, mode, import date, short ID; select, rename, import, export, inspect original generation configuration/checksum and related-run counts. Load existing config as a new generation draft; preserve cutoff timestamp if the date is unchanged. Loading settings does not recreate the original reality (inherited randomness remains incomplete).
- Sidebar: category navigation and compact active reality summary; selection scoped to database and retained in current Streamlit session. New generation/import activates the reality. Other categories retain existing selectors until reviewed. No persistent global selection across browser sessions.
- Presentation-only name metadata stored in dali_reality.dataset_names, created lazily on first name save, with a foreign key to generation_runs. Names local to database, not embedded in immutable snapshots, not included in original JSON exports. Blank name restores derived label. Duplicate names allowed, with timestamp/short ID disambiguation. No snapshot or storage schema version changes.
- Current app limits retained (1–1000 patients, 1–30 visits, 10k total). Existing configuration validator is authoritative; preview does not guarantee successful generation. No change to generator, documentation, attachment, canonical serialization, or raw clinical tables. No new dependencies.

## Review
Run python -m pytest -xq (expected 61 tests with UI dependencies; local execution pending). Test initial manual defaults, switch controlled/configurable, edit JSON then switch back, generate, explore, select a saved reality, rename it, load its configuration, generate a second reality and confirm new selection. Test existing documentation/attachment workflow. Verify original snapshot checksum remains equal after rename. Existing DBs should work with or without names table. No migration of existing records required.

## Not in this PR
Mutation preview and auto-selection, unified documentation narrative renderer, other three category designs, clinical scenario expansion and FHIR. Full repo inventory/review still pending.
