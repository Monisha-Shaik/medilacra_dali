"""MediLacra DALI — local synthetic reality workbench."""
from datetime import date
import json
from pathlib import Path

import streamlit as st
import pandas as pd

from hl7_demo.inspect_reality import generate
from hl7_demo.reality_config import load_generation_config
from hl7_demo.medication_reference import load_medications, load_allergens, load_reactions
from storage_dali import persist_snapshot, export_snapshot
from utils.db import get_db_path
from workbench import available_runs, entity_frame, run_counts, select_query
from documentation.workbench_pages import documentation_page, attachment_page, comparison_page


st.set_page_config(page_title="MediLacra DALI", layout="wide")
st.title("MediLacra DALI")
st.caption("Drug Allergy Labeling Investigations · synthetic reality and experimental records")


def json_bytes(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n").encode()


def table(frame, name, key):
    if frame.empty:
        st.info("No records.")
        return
    st.dataframe(frame, hide_index=True, use_container_width=True)
    st.download_button("Download CSV", frame.to_csv(index=False).encode(),
                       file_name=f"{name}.csv", mime="text/csv", key=key)


def run_selector(db, key):
    runs = available_runs(db)
    if not runs:
        st.info("No persisted DALI runs. Generate or import one first.")
        return None
    labels = {r["run_id"]: f'{r["run_id"]} · {r["patient_count"]} patients · {r["as_of"]}'
              for r in runs}
    return st.selectbox("Generation run", list(reversed(labels)), format_func=labels.get, key=key)


def generate_page(db):
    st.header("Generate Reality")
    cfg = load_generation_config()
    with st.form("generation"):
        c1, c2, c3 = st.columns(3)
        patients = c1.number_input("Patients", 1, 1000, 3)
        visits = c2.number_input("Encounters per patient", 1, 30, 3)
        cutoff = c3.date_input("History cutoff", date.today())
        exercise = st.checkbox("Controlled reaction exercise", value=True,
            help="Cycles allergic reaction, nonallergic reaction, matched exposure with no reaction.")
        lock = st.checkbox("Use medication/allergy seed", value=True)
        seed = st.number_input("Seed", 0, 10000000, 43)
        with st.expander("Generation configuration"):
            st.caption("Synthetic experiment controls, not clinical probabilities. Exercise mode overrides selected controls.")
            raw = st.text_area("JSON configuration", json.dumps(cfg, indent=2), height=440)
        submit = st.form_submit_button("Generate and persist", type="primary")
    if submit:
        try:
            overrides = json.loads(raw)
            if not isinstance(overrides, dict):
                raise ValueError("Configuration must be a JSON object")
            if int(patients) * int(visits) > 10000:
                raise ValueError("Workbench limit: 10,000 encounters per run")
            with st.spinner("Generating and persisting synthetic reality"):
                snapshot = generate(int(patients), int(seed) if lock else None, exercise,
                                    encounters_per_patient=int(visits), as_of=cutoff.isoformat(),
                                    config_overrides=overrides)
                result = persist_snapshot(snapshot, db)
            st.session_state["last_generation"] = {"db": db, "snapshot": snapshot, "result": result}
        except Exception as exc:
            st.error(f"Generation/import failed: {exc}")
    last = st.session_state.get("last_generation")
    if last and last["db"] == db:
        result, snapshot = last["result"], last["snapshot"]
        st.success(f'Persisted generation run {result["run_id"]}')
        st.dataframe(pd.DataFrame(list(result["counts"].items()), columns=["Entity", "Count"]),
                     hide_index=True, use_container_width=True)
        st.download_button("Download raw reality JSON", json_bytes(snapshot),
                           file_name=f'{result["run_id"]}.json', mime="application/json")
    st.divider()
    st.subheader("Import an existing raw reality")
    uploaded = st.file_uploader("Longitudinal JSON snapshot", type=["json"])
    if st.button("Import snapshot", disabled=uploaded is None):
        try:
            result = persist_snapshot(json.loads(uploaded.getvalue()), db)
            st.success(("Imported" if result["imported"] else "Already present") +
                       f' · {result["run_id"]}')
            st.json(result["counts"])
        except Exception as exc:
            st.error(f"Import failed: {exc}")


def explorer_page(db):
    st.header("Reality Explorer")
    run = run_selector(db, "explorer_run")
    if not run:
        return
    patients = entity_frame(db, run, "patients")
    if patients.empty:
        st.info("No patients in this run.")
        return
    names = dict(zip(patients.patient_id, patients.patient_name))
    patient = st.selectbox("Patient", list(names),
                           format_func=lambda x: f"{names[x]} · {x}", key=f"patient_{run}")
    with st.expander("Patient demographics"):
        st.json(patients.loc[patients.patient_id == patient].iloc[0].drop("run_id").to_dict())
    allergies = entity_frame(db, run, "patient_allergies", patient_id=patient)
    st.subheader("Underlying susceptibility")
    if not allergies.empty:
        refs = entity_frame(db, run, "allergens")[["allergen_id", "substance"]]
        allergies = allergies.merge(refs, on="allergen_id", how="left")
    table(allergies, "patient_allergies", "allergy_csv")
    st.subheader("Longitudinal exposure history")
    history = entity_frame(db, run, "exposure_history", patient_id=patient)
    table(history, "exposure_history", "history_csv")
    encounters = entity_frame(db, run, "encounters", patient_id=patient).sort_values("admit_datetime")
    st.subheader("Encounters")
    table(encounters, "encounters", "encounters_csv")
    if encounters.empty:
        return
    enc_labels = {row.encounter_id: f"{row.admit_datetime} · {row.hospital_service} · {row.encounter_id}"
                  for row in encounters.itertuples()}
    chosen = st.selectbox("Encounter details", list(enc_labels), format_func=enc_labels.get,
                          key=f"encounter_{run}_{patient}")
    orders = entity_frame(db, run, "medication_orders", patient_id=patient, encounter_id=chosen)
    admins = entity_frame(db, run, "medication_administrations", patient_id=patient, encounter_id=chosen)
    reactions = entity_frame(db, run, "allergic_reactions", patient_id=patient)
    outcomes = entity_frame(db, run, "medication_outcomes", patient_id=patient)
    # Attribute post-discharge reactions by their originating administration,
    # not by reaction.encounter_id, which may correctly be NULL.
    ids = set(admins.administration_id)
    reactions = reactions[reactions.administration_id.isin(ids)]
    outcomes = outcomes[outcomes.administration_id.isin(ids)]
    tabs = st.tabs(["Orders", "Administrations", "Allergic reactions", "Outcomes"])
    for tab, frame, label in zip(tabs, [orders, admins, reactions, outcomes],
                                 ["orders", "administrations", "allergic_reactions", "outcomes"]):
        with tab:
            table(frame, label, f"enc_{label}")


def sql_page(db):
    st.header("SQL Viewer")
    st.caption("Local read-only SELECT queries. Include run_id in joins between generated entities.")
    if not Path(db).is_file():
        st.info("Generate or import a run first.")
        return
    st.code("SELECT * FROM dali_reality.exposure_history ORDER BY run_id, patient_id, administered_at", language="sql")
    sql = st.text_area("SQL", "SELECT * FROM dali_reality.exposure_history\nORDER BY run_id, patient_id, administered_at", height=180)
    limit = st.number_input("Maximum returned rows", 1, 10000, 1000)
    if st.button("Run query", type="primary"):
        try:
            df, truncated = select_query(db, sql, int(limit))
            st.session_state["last_query"] = (db, sql, int(limit), df, truncated)
        except Exception as exc:
            st.session_state.pop("last_query", None)
            st.error(str(exc))
    last = st.session_state.get("last_query")
    if last and last[:3] == (db, sql, int(limit)):
        if last[4]:
            st.warning("Result truncated to the selected row limit.")
        table(last[3], "query", "query_csv")


def reference_page(db):
    st.header("Reference Data")
    runs = available_runs(db)
    options = [None] + [r["run_id"] for r in reversed(runs)]
    run = st.selectbox("Catalog version", options,
                       format_func=lambda x: "Current local reference files" if x is None else x)
    for name, loader in (("medications", load_medications), ("allergens", load_allergens),
                         ("reactions", load_reactions)):
        st.subheader(name.capitalize())
        frame = entity_frame(db, run, name) if run else pd.DataFrame(list(loader().values()))
        table(frame, name, f"ref_{name}")


def runs_page(db):
    st.header("Generation Runs")
    runs = available_runs(db)
    if not runs:
        st.info("No persisted DALI runs.")
        return
    table(pd.DataFrame(runs), "generation_runs", "runs_csv")
    run = run_selector(db, "provenance_run")
    if run:
        snapshot = export_snapshot(run, db)
        st.subheader("Generation provenance")
        st.json(snapshot["generation"])
        st.dataframe(pd.DataFrame(list(run_counts(db, run).items()), columns=["Entity", "Count"]),
                     hide_index=True, use_container_width=True)
        st.download_button("Export original reality JSON", json_bytes(snapshot),
                           file_name=f'{run.replace(":", "-")}.json', mime="application/json")


with st.sidebar:
    st.header("Workbench")
    page = st.radio("Page", ["Generate Reality", "Reality Explorer", "SQL Viewer",
                             "Reference Data", "Generation Runs", "Documentation Generator",
                             "Attachment Lab", "Record Comparison"])
    db = st.text_input("DuckDB path", get_db_path())
    st.caption("Local synthetic data. No patient data from clinical systems.")

try:
    if not db.strip():
        st.warning("Enter a database path.")
    else:
        db = str(Path(db).expanduser().resolve())
        {"Generate Reality": generate_page, "Reality Explorer": explorer_page,
         "SQL Viewer": sql_page, "Reference Data": reference_page,
         "Generation Runs": runs_page, "Documentation Generator": documentation_page,
         "Attachment Lab": attachment_page, "Record Comparison": comparison_page}[page](db)
except Exception as exc:
    st.error(f"Workbench error: {exc}")
