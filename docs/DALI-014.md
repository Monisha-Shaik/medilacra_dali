# DALI-014 — Raw reality persistence
Date: 2026-11-30. Base: a3bae4cfc11164fcb999cf82a43adebf6778b433.
Prior runtime evidence supplied by user: 19 tests passed, 108 inherited timestamp deprecation warnings; exercise produced 3 patients, 9 encounters/orders/administrations/outcomes, 3 allergies and 3 allergic reactions, with 3 of each outcome type.

## Design
The inherited DuckDB connection utility is reused unchanged. Its main-schema patient/encounter tables omit raw fields and use global IDs; extending those tables in place would break the legacy contract or overwrite runs. DALI instead uses the same database file with a dedicated `dali_reality` schema: generation_runs, medications, allergens, reactions, patients, encounters, patient_allergies, medication_orders, medication_administrations, allergic_reactions, medication_outcomes. Eleven tables total. Every clinical and reference primary key is (run_id, entity_id); foreign keys use the same run scope. Catalog entries are snapshotted per run, not shared across changing versions. Existing main tables and APIs remain unchanged.

One transaction creates the schema and imports the run, all catalogs, and all entities. The Python validator checks current longitudinal shape, required fields, link integrity, same-patient/encounter consistency, timing, susceptibility, actor attribution, and exactly one outcome per administration. DuckDB enforces composite primary and foreign keys plus selected uniqueness. No upsert/delete of persisted reality. A constraint failure rolls back the transaction.

## Provenance and run identity
New generated JSON contains a random run UUID, source Git HEAD and dirty flag (unknown if Git unavailable), in addition to the existing config, seed, cutoff and exercise metadata. Git HEAD plus dirty status is not proof of exact source content. Older longitudinal snapshots without run UUID use a SHA-256 content-derived ID and retain unknown source revision. Same canonical JSON + same run ID is a no-op; same run ID with different content is rejected. Distinct run IDs can contain identical raw IDs without cross-linking.

The canonical JSON (sorted object keys, original list order, UTF-8, no nonfinite numbers) and its SHA-256 are retained in generation_runs alongside typed relational records. Export restores the original JSON data and verifies its checksum; it is not a byte-for-byte reconstruction of the original formatting or a re-export of edited SQL rows. Raw rows are intended immutable through this API, not protected against arbitrary SQL writes. Seed is not a full replay guarantee. Existing pre-longitudinal JSON lacking outcomes and actor information is not auto-migrated or fabricated.

## Inspection
```bash
python -m pytest -q
python -m hl7_demo.persist_reality --db output/dali.duckdb import output/dali-longitudinal-exercise.json
python -m hl7_demo.persist_reality --db output/dali.duckdb list
python -m hl7_demo.persist_reality --db output/dali.duckdb history RUN_ID
python -m hl7_demo.persist_reality --db output/dali.duckdb export RUN_ID --out output/dali-export.json
```
Use the run_id printed by import or list. Import the same JSON twice to verify idempotence. Ordinary population and new exercise files can coexist. Defaults follow MEDILACRA_DB_PATH or data/medilacra.duckdb; explicit --db is recommended for the first local validation.

```sql
SELECT run_id, patient_id, ingredient_name, administered_at, outcome_type,
       reaction_name, reaction_onset_at, reaction_resolved_at
FROM dali_reality.exposure_history
WHERE run_id = ?
ORDER BY patient_id, administered_at;
```

## Validation and scope
Eight new tests cover roundtrip, history, re-import, collision rejection, cross-run raw ID reuse, legacy snapshot fallback, broken relationships, transactional rollback, coexistence with main-schema storage, and empty exposure runs. Runtime validation pending in user's environment. No changes to clinical model, clinical assumptions, documentation, Streamlit or FHIR. No external dependencies.

## Correction — catalog/schema collision
User local test at cb31f549: 8 failed, 19 passed. All 8 failures were the same BinderException in schema creation: the filename dali.duckdb creates a catalog named dali, which is ambiguous with the schema dali. No persistence tests reached their intended assertions. Resolve the actual catalog with current_database(), quote its identifier, and use three-part names in schema DDL, DML, view definitions and the inspection CLI. Foreign key targets are within the same schema and use unqualified table names. Existing tests retain dali.duckdb and explicitly query dali.dali.<table>; add a second filename with spaces. No change to logical schema or generated data. In the SQL example above, dali.dali is the catalog/schema pair for output/dali.duckdb; for a differently named file, replace the first component with its catalog name. Runtime validation pending.

## Second correction — eliminate the collision
User local test at 13501f7: 8 failed, 20 passed. Fully qualified names allowed the tables to be created, but creating exposure_history still raised the same ambiguity. The alternate-filename regression passed. Rather than keep patching individual bindings, reserve a different schema name, dali_reality; reject a file catalog of that name with a clear error. All typed tables, constraints, CLI operations and the view remain. View body references are schema-qualified to avoid embedding a file-specific catalog. Existing tests still use dali.duckdb; explicit SQL names now use dali.dali_reality.<table> or dali_reality.<table>. Add tests for the reserved filename and for detecting an earlier development schema instead of silently hiding its data. Failed transactions are expected to roll back; do not delete a database to retest. No migration is attempted for any successfully persisted old-schema database. Runtime execution pending: DuckDB unavailable in author environment.
