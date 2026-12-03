# Checkpoint C.1 — Controlled longitudinal reality (DALI-025)
Date: 2026-12-02. Implementation: Radiant Control. Base: accepted B.5 at 8123c4f.
Owner authorized the Checkpoint C plan. This PR is the first of four reviewable batches; C.2–C.4 remain pending.

## Changes
- JSON catalog of eight explicit one-patient histories R01–R08; fixed patient, provider, encounter and event identities; fixed times; existing medication/allergen/reaction catalog and dataclasses.
- R04: same ingredient exposure before susceptibility onset, subsequent allergic event and bounded no-reaction exposure; persistent susceptibility.
- R05: prior allergic event and later prescription without administration; no outcome fabricated.
- R02/R07: no susceptibility; nonallergic effect and clean exposure respectively. R06 severe modeled bronchospasm; R08 two distinct susceptibilities and matching reactions.
- No changes to existing stochastic/exercise generation, storage schema, package formats, documentation generator or clinical assessment.
- Existing snapshot validator already enforces active susceptibility at exposure, chronology, reference integrity and outcome completeness; reuse it.
- Explicit fixed fixtures bypass uncontrolled inherited Faker/random/UUID calls. Stable run UUID derived from complete canonical snapshot content excluding run ID (including current source revision/dirty observation). The same fixture at different software revisions can have a different snapshot identity. No separate per-execution tracking; full population reproducibility remains E. The fixture specification hash is not a complete snapshot hash.
- Configuration is ordinary schema v1 for compatibility. Probability defaults are NOT applied to controlled fixtures. The explicit catalog governs events. One fixture per snapshot because existing validator expects equal encounter counts per patient.
- All fixtures currently outpatient; emergency remains available through existing population generation. Demographic/provider details are fixed synthetic context, not clinically representative. Severe manifestation is not a clinical diagnosis or allergy criticality assessment.
- No negative evaluation, relabeling, new drug class, clinical inference, FHIR, or terminology expansion in C.1.
- Dataset friendly labels are research-side and must not be used for blinded delivery.

## Local validation
```bash
conda activate dali
cd ~/code/medilacra_dali
python -m pytest -xq tests/test_controlled_reality.py
python -m pytest -xq
python -m hl7_demo.controlled_reality R04 --out /tmp/dali-R04.json
python -m hl7_demo.persist_reality --db /tmp/dali-c1.duckdb import /tmp/dali-R04.json
python -m streamlit run medi_lacra_app.py --server.address 127.0.0.1 --server.port 8502
```
In Reality / Generate use controlled fixture selector; persist and inspect R04, R05, R06 and R08. R04 expected 1 susceptibility, 3 orders, 3 administrations, 1 allergic reaction and 3 outcomes. R05 expected 2 orders, 1 administration, 1 outcome. Verify the original exercise remains unchanged.
New tests specify independent expected counts, chronology, deterministic content, prior documentation compatibility and persistence. Tests authored, not claimed executed locally by RC. CI and owner execution pending. Clinical collaborator review of synthetic histories remains outstanding.

Next: C.2 (DALI-026 documentation expansion) after review.
