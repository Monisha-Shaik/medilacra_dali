# medilacra_dali

**Medilacra Drug Allergy Investigations (DALI)**

Experimental extension of MediLacra's synthetic clinical reality generators. The initial goal is to generate linked patient, encounter, medication and allergy realities before introducing any message representation or clinical inference.

## Baseline

This is a scoped, source-preserving import of the raw entity generators and DuckDB persistence from [MediLacra main](https://github.com/natosit-dev/medilacra/tree/9a55f0f2dc7f120a98021ac0d9def43e83bc8b5b). See [the baseline manifest](docs/baseline-manifest.json) for exact source blob hashes and exclusions. The original baseline is preserved in Git history. Subsequent DALI development adds medication and allergy generation and optional dated encounter history.

The imported code retains the upstream AGPL v3 license; no relicensing is implied. The destination repository's initial GPL v2 template is superseded by the original upstream license for this baseline.

## Local baseline check

From the repository root in an isolated Python environment:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -c 'from hl7_demo.generators import gen_patient, gen_encounter; p=gen_patient(); e=gen_encounter(p.patient_id); print(p); print(e)'
```

The baseline passed six local tests and the initial medication/allergy phase passed thirteen local tests, as reported by the user on 2026-11-30. This is synthetic test data only; never load real patient data or credentials into the repository.

## Scope

No FHIR, HL7 message serialization, PIQI, SMART on FHIR or UI is added in this repository phase. Existing upstream scenario YAML is retained unchanged; new configuration can use JSON.

## Inspect raw longitudinal reality

```bash
python -m hl7_demo.inspect_reality --patients 3 --encounters-per-patient 3 --seed 43 --as-of 2026-11-30 --exercise-reactions --out output/dali-longitudinal-exercise.json
```

The exercise deliberately produces an allergic, nonallergic and no-reaction outcome for each patient's three visits. Ordinary generation uses [JSON controls](config/generation.json); override them with `--config PATH`. Omit `--encounters-per-patient` for the one-visit default. See [decisions and scope](docs/DALI-007-013.md). No downstream representations yet.

## Persist and inspect reality in DuckDB

```bash
python -m hl7_demo.persist_reality --db output/dali.duckdb import output/dali-longitudinal-exercise.json
python -m hl7_demo.persist_reality --db output/dali.duckdb list
```

See [DALI-014](docs/DALI-014.md) for schema, run-scoped identity, import/export and the exposure history view. The inherited main-schema storage remains unchanged; DALI's full-fidelity records live in the `dali_reality` schema. No new dependencies.

DuckDB names the database catalog after the file stem. For `output/dali.duckdb`, use `dali_reality.exposure_history` (or `dali.dali_reality.exposure_history`) in direct SQL. The persistence CLI resolves the catalog automatically. The filename stem `dali_reality` is reserved to prevent catalog/schema ambiguity.

## Local Streamlit workbench

```bash
python -m pip install -r requirements-ui.txt
python -m streamlit run medi_lacra_app.py --server.address 127.0.0.1
```

Set the DuckDB path in the sidebar (for example `output/dali.duckdb`). Generate Reality, Reality Explorer, SQL Viewer, Reference Data and Generation Runs use the same raw generation/persistence APIs as the CLI. See [DALI-015](docs/DALI-015.md).
