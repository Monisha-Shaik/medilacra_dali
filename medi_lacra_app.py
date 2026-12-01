"""MediLacra DALI — local synthetic reality workbench."""
from pathlib import Path
import logging

import streamlit as st
import pandas as pd

from hl7_demo.medication_reference import load_medications, load_allergens, load_reactions
from utils.db import get_db_path
from workbench import available_runs, entity_frame, select_query
from workbench_ui import table
from reality_workbench import reality_page, sidebar_summary
from documentation.workbench_pages import attachment_page, comparison_page
from documentation.clinical_workspace import clinical_page, sidebar_clinical


st.set_page_config(page_title="MediLacra DALI", layout="wide")
st.title("MediLacra DALI")
st.caption("Drug Allergy Labeling Investigations · synthetic reality and experimental records")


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


with st.sidebar:
    st.header("Workbench")
    category = st.radio("Category", ["Reality", "Clinical Workflow", "Experiments", "Utilities"],
                        key="category")
    db = st.text_input("DuckDB path", get_db_path())
    st.caption("Local synthetic data. No patient data from clinical systems.")

try:
    if not db.strip():
        st.warning("Enter a database path.")
    else:
        db = str(Path(db).expanduser().resolve())
        if category == "Reality":
            reality_page(db)
        elif category == "Clinical Workflow":
            clinical_page(db)
        elif category == "Experiments":
            view = st.radio("Experiment workspace", ["Attachment Lab", "Record Comparison"],
                            horizontal=True, key="experiment_view")
            {"Attachment Lab": attachment_page, "Record Comparison": comparison_page}[view](db)
        else:
            view = st.radio("Utilities workspace", ["SQL Viewer", "Reference Data"],
                            horizontal=True, key="utilities_view")
            {"SQL Viewer": sql_page, "Reference Data": reference_page}[view](db)
        with st.sidebar:
            sidebar_summary(db)
            sidebar_clinical(db)
except Exception as exc:
    logging.getLogger("MediLacra").exception("Workbench operation failed")
    st.error(f"Workbench error: {exc}")
