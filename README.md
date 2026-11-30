# medilacra_dali

**Medilacra Drug Allergy Investigations (DALI)**

Experimental extension of MediLacra's synthetic clinical reality generators. The initial goal is to generate linked patient, encounter, medication and allergy realities before introducing any message representation or clinical inference.

## Baseline

This is a scoped, source-preserving import of the raw entity generators and DuckDB persistence from [MediLacra main](https://github.com/natosit-dev/medilacra/tree/9a55f0f2dc7f120a98021ac0d9def43e83bc8b5b). See [the baseline manifest](docs/baseline-manifest.json) for exact source blob hashes and exclusions. Existing patient, encounter, observation and transaction generators are unchanged. Medication and allergy generators have not been implemented yet.

The imported code retains the upstream AGPL v3 license; no relicensing is implied. The destination repository's initial GPL v2 template is superseded by the original upstream license for this baseline.

## Local baseline check

From the repository root in an isolated Python environment:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python -c 'from hl7_demo.generators import gen_patient, gen_encounter; p=gen_patient(); e=gen_encounter(p.patient_id); print(p); print(e)'
```

The baseline has been checked for source blob identity but not executed as part of the import. This is synthetic test data only; never load real patient data or credentials into the repository.

## Scope

No FHIR, HL7 message serialization, PIQI, SMART on FHIR, UI, or medication/allergy modeling is added in this baseline. Existing upstream scenario YAML is retained unchanged; new configuration can use JSON.
