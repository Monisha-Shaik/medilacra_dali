# medilacra_dali

**Medilacra Drug Allergy Labeling Investigations (DALI)**

Experimental extension of MediLacra's synthetic clinical reality generators. The initial goal is to generate linked patient, encounter, medication and allergy realities before introducing any message representation or clinical inference.

## Getting started

DALI is a local research workbench. You need Git and Python 3.13 (the development environment used for testing), plus Conda or another Python environment manager. Run the commands in a terminal; on Windows, WSL2 is the development environment used so far.

### First-time installation

Clone the default branch:

```bash
git clone https://github.com/natosit-dev/medilacra_dali.git
cd medilacra_dali
conda create -n dali python=3.13 -y
conda activate dali
python -m pip install -r requirements-ui.txt
python -m pytest -xq
```

If you already have a suitable Python 3.13 environment, you can reuse it rather than creating another one.

### Updating an existing checkout

From the repository root, with main checked out:

```bash
conda activate dali
git pull --ff-only
python -m pip install -r requirements-ui.txt
python -m pytest -xq
```

If your checkout is on another branch, run `git fetch origin` and `git switch main` first. Do not discard local changes to force an update.

### Launch the workbench

```bash
python -m streamlit run medi_lacra_app.py --server.address 127.0.0.1
```

Open [http://localhost:8501](http://localhost:8501) in your browser. No external clinical services or API credentials are needed. Package installation and cloning require internet access; ordinary local workbench use does not.

### First exercise

1. On **Generate Reality**, choose a database path such as `output/dali.duckdb` in the sidebar.
2. Keep the default three patients, three encounters per patient, seed 43 and controlled reaction exercise enabled.
3. Select **Generate and persist**. Expect three patients, nine encounters, three patient allergies, nine medication orders, nine administrations, three allergic reactions and nine exposure outcomes.
4. On **Reality Explorer**, select the generation run and a patient. Inspect the three visits and their allergic, nonallergic and no-reaction outcomes.
5. Use **SQL Viewer**, **Reference Data** and **Generation Runs** to inspect and export the generated records. The latter exports the original JSON snapshot.

All data is synthetic. The controlled exercise is a mechanism test, not a clinically representative population. Generated data and database files stay local; never upload real patient information or credentials. To reopen the same data later, use the same database path.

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

The local Streamlit workbench inspects raw synthetic reality. Deterministic documentation and attachment are available via CLI and workbench. FHIR, HL7 message serialization, PIQI, SMART on FHIR and clinical reconciliation are outside the current implementation. See [build plan](docs/BUILD-PLAN.md). Existing upstream scenario YAML is retained unchanged; new configuration can use JSON.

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

## Generate baseline clinical documentation

```bash
python -m documentation.inspect_documentation output/dali-longitudinal-exercise.json \\
  --out output/dali-documentation.json \\
  --evidence-out output/dali-documentation-evidence.json
```

The documentation file contains only the baseline recorded entities and templated notes. The separate evaluation manifest contains truth links and checksums. Same exact source snapshot and catalog yield identical output. No mutation at this stage. See [DALI-017–020](docs/DALI-017-020.md).

## Attach and mutate clinical documentation

Keep the original reality and documentation JSONs. The attachment CLI generates a separate variant and mutation evidence:

```bash
python -m documentation.inspect_attachment output/dali-documentation.json config/attachment/missing_outcome.json --out output/dali-missing-outcome.json --evidence-out output/dali-missing-outcome-evidence.json
```

To inspect existing documentation in the workbench, import its source reality and then baseline+evidence into the same database:

```bash
python -m hl7_demo.persist_reality --db output/dali.duckdb import output/dali-longitudinal-exercise.json
python -m documentation.persist --db output/dali.duckdb import output/dali-documentation.json output/dali-documentation-evidence.json
python -m documentation.persist --db output/dali.duckdb list documentation
```

Launch Streamlit, choose the same DB, and use Clinical Workflow (Generate / Chart Review / Datasets) and Experiments (Configure / Compare / Datasets). Presets target the controlled three-patient exercise. Control preserves all 45 records; missing outcome removes three outcome records and updates their notes. See [DALI-021–024](docs/DALI-021-024.md) for CLI, storage, audit and limitations. Clinical exports exclude evaluation manifests; the local database itself is not a security boundary.

## Reality workspace (consolidation)

Reality → Generate / Explore / Datasets. Start with the default three-patient controlled exercise, or switch to configurable population for manual generation parameters. Advanced JSON is optional. Saved datasets can be named, selected, imported, exported and loaded as a new generation draft. Dataset names are local presentation metadata; original reality IDs and checksums do not change. Utilities contains SQL Viewer and Reference Data. See [Reality consolidation](docs/CONSOLIDATION-REALITY.md).

## Clinical Workflow workspace

Select the active reality, generate a named clinical dataset, then review the chart or inspect structured records. In Datasets, prepare a research ZIP (source reality, clinical JSON, CSV projections, evaluation evidence and checksummed manifest) or a clinical-only ZIP. Import a full research package into a new or existing database without regenerating the source. New documentation and attachments use the shared v2 note renderer; earlier runs remain intact. See [Clinical Workflow consolidation](docs/CONSOLIDATION-CLINICAL-WORKFLOW.md).


## Experiments workspace

Select a reality and clinical dataset, choose a preset (or configure ordered
information changes), preview the result and explicitly apply it. Compare uses
a shared patient selector and clinical chart renderer; research differences are
separate from the recorded clinical chart. Datasets supports naming and portable
research ZIP export/restoration, including original reality, clinical baseline,
attached representation, configuration and evaluation evidence. Clinical-only
ZIPs exclude the baseline, reality and evaluation evidence.

Checkpoint B.3: owner local regression suite 80 passed at 789302e; targeted
mutations and lossless repeated restoration demonstrated. See
[Experiments consolidation and validation](docs/CONSOLIDATION-EXPERIMENTS.md).
