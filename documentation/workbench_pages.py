"""Thin Streamlit pages for the documentation and attachment APIs."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from documentation.generators import TABLES, generate_documentation
from documentation.cases import mislabeled_reaction_config
from storage_dali import export_snapshot
from storage_documentation import (list_runs, export_documentation, export_attachment,
                                   persist_documentation, persist_attachment)
from workbench import available_runs

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config/attachment"


def download(label, data, name, key):
    st.download_button(label, json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                       file_name=name, mime="application/json", key=key)


def select_run(db, kind, key, source=None):
    runs = list_runs(kind, db)
    if source is not None:
        runs = [r for r in runs if r["source_run_id"] == source]
    if not runs:
        st.info(f"No persisted {kind} runs.")
        return None
    labels = {r["run_id"]: f'{r["run_id"]} · {r["case_id"] or "baseline"}' for r in reversed(runs)}
    return st.selectbox(f"{kind.capitalize()} run", list(labels), format_func=labels.get, key=key)


def counts(snapshot):
    return pd.DataFrame([{"Entity": t, "Count": len(snapshot[t])} for t in TABLES])


def browse(snapshot, key):
    st.dataframe(counts(snapshot), hide_index=True, use_container_width=True)
    patients = sorted({r["patient_id"] for t in TABLES for r in snapshot[t]})
    if not patients:
        st.info("No attached records.")
        return
    patient = st.selectbox("Patient", patients, key=key + "_patient")
    entity = st.selectbox("Record type", list(TABLES), key=key + "_entity")
    rows = [r for r in snapshot[entity] if r["patient_id"] == patient]
    if not rows:
        st.info("No records of this type for selected patient.")
        return
    ids = {r["documentation_id"]: r for r in rows}
    record = ids[st.selectbox("Documentation record", list(ids), key=key + "_record")]
    if entity == "clinical_notes":
        st.text(record["text"])
    st.json(record)


def documentation_page(db):
    st.header("Documentation Generator")
    st.caption("Deterministic complete-information baseline; no attachment or mutation.")
    runs = available_runs(db)
    if not runs:
        st.info("Generate or import raw reality first.")
        return
    reality = st.selectbox("Reality run", [r["run_id"] for r in reversed(runs)], key="doc_reality")
    if st.button("Generate and persist documentation", type="primary"):
        baseline, evidence = generate_documentation(export_snapshot(reality, db))
        result = persist_documentation(baseline, evidence, db)
        st.success(f"Persisted documentation run {result['run_id']}")
    with st.expander("Import existing documentation and evidence"):
        baseline_file = st.file_uploader("Documentation JSON", type=["json"], key="doc_import")
        evidence_file = st.file_uploader("Documentation evidence JSON", type=["json"], key="doc_evidence_import")
        if st.button("Import documentation", disabled=baseline_file is None or evidence_file is None):
            result = persist_documentation(json.loads(baseline_file.getvalue()),
                                           json.loads(evidence_file.getvalue()), db)
            st.success(f"Persisted documentation run {result['run_id']}")
    run = select_run(db, "documentation", "doc_preview_run", source=reality)
    if run:
        baseline, evidence = export_documentation(run, db)
        browse(baseline, "doc_" + run)
        download("Export documentation JSON", baseline, f"{run}.documentation.json", "doc_download")
        download("Export evaluation-only evidence", evidence, f"{run}.evidence.json", "doc_ev_download")


def attachment_page(db):
    st.header("Attachment Lab")
    st.caption("Build an independent chart variant without modifying baseline documentation or reality.")
    run = select_run(db, "documentation", "attach_source")
    if not run:
        return
    baseline, evidence = export_documentation(run, db)
    presets = {p.stem: p for p in sorted(CONFIG_DIR.glob("*.json"))}
    names = ["control"] + [n for n in presets if n != "control"] + ["mislabeled reaction"]
    preset = st.selectbox("Attachment configuration", names, key="attach_preset")
    suffix = preset
    if preset == "mislabeled reaction":
        reactions = {r["documentation_id"]: r for r in baseline["recorded_reactions"]
                     if r["classification"] == "nonallergic_reaction"}
        if not reactions:
            st.info("No nonallergic reaction records in this baseline.")
            return
        reaction_id = st.selectbox("Nonallergic reaction", list(reactions),
                                   format_func=lambda k: reactions[k]["patient_id"] + " · " +
                                   reactions[k]["medication"]["display"], key="mislabel_reaction")
        ingredients = {e["code"]: {k: e[k] for k in ("system", "code", "display")}
                       for e in evidence["terminology_catalog"]["entries"] if e["role"] == "ingredient"}
        ingredient = st.selectbox("Ingredient to assert (choose deliberately)", list(ingredients),
                                  format_func=lambda k: ingredients[k]["display"], key="mislabel_ingredient")
        config = mislabeled_reaction_config(baseline, reaction_id, ingredients[ingredient])
        suffix += reaction_id + ingredient
    else:
        config = json.loads(presets[preset].read_text(encoding="utf-8"))
    st.caption("Preset selectors are scoped to the three-patient controlled exercise. Edit match counts or selectors for other baselines.")
    raw = st.text_area("Attachment JSON", json.dumps(config, indent=2), height=420,
                       key="config_" + run + suffix)
    if st.button("Apply and persist attachment", type="primary"):
        result = persist_attachment(run, json.loads(raw), db)
        st.success(f"Persisted attachment run {result['run_id']}")
    chosen = select_run(db, "attachment", "attach_preview", source=run)
    if chosen:
        variant, manifest = export_attachment(chosen, db)
        st.write(f"Changed records: {len(manifest['changes'])}")
        browse(variant, "variant_" + chosen)
        download("Export clinical variant JSON", variant, f"{chosen}.clinical.json", "variant_download")
        download("Export evaluation-only mutation evidence", manifest, f"{chosen}.evidence.json", "variant_ev_download")


def comparison_page(db):
    st.header("Record Comparison")
    run = select_run(db, "attachment", "compare_run")
    if not run:
        return
    variant, manifest = export_attachment(run, db)
    baseline, _ = export_documentation(manifest["documentation_run_id"], db)
    st.caption("Research-only comparison; evidence must not be supplied to a future clinical application.")
    st.write(f"Baseline: {manifest['documentation_run_id']}")
    st.write(f"Attachment: {run}")
    st.dataframe(pd.DataFrame([{"Entity": t, "Baseline": len(baseline[t]), "Attached": len(variant[t])}
                               for t in TABLES]), hide_index=True, use_container_width=True)
    changes = manifest["changes"]
    if not changes:
        st.success("Control: all record contents and memberships unchanged.")
    else:
        st.write(f"{len(changes)} changed records")
        choices = {c["documentation_id"]: c for c in changes}
        chosen = st.selectbox("Changed record", list(choices),
                              format_func=lambda k: choices[k]["entity"] + " · " + k,
                              key="compare_record")
        c = choices[chosen]
        left, right = st.columns(2)
        left.subheader("Baseline")
        if c["before"] is None:
            left.info("Not present")
        else:
            left.json(c["before"])
        right.subheader("Attached")
        if c["after"] is None:
            right.info("Not attached")
        else:
            right.json(c["after"])
    with st.expander("Evaluation-only operation log"):
        st.json(manifest["operations"])
    download("Export clinical variant JSON", variant, f"{run}.clinical.json", "compare_download")
    download("Export evaluation-only mutation evidence", manifest, f"{run}.evidence.json", "compare_evidence")
