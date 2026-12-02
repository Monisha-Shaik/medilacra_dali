"""Thin read-only Utilities workspace."""
from pathlib import Path
import pandas as pd
import streamlit as st

from dataset_registry import dataset_registry, dataset_label
from clinical_registry import clinical_registry, clinical_label
from clinical_context import active_clinical
from experiment_context import active_experiment
from reality_workbench import active_reality
from workbench import select_query
from workbench_ui import table
from utilities import (database_catalog, table_query, example_queries, reference_entities,
                       terminology_catalog, filter_terminology)


def reconcile_utility_database(db):
    if st.session_state.get("utility_database") != db:
        st.session_state["utility_database"] = db
        st.session_state.pop("last_query", None)
        st.session_state.pop("utility_lineage_report", None)


def active_ids(db):
    reality = active_reality(db, dataset_registry(db))
    clinical = active_clinical(db, reality)
    experiment = active_experiment(db, clinical)
    return {"reality":reality,"clinical":clinical,"experiment":experiment}


def sql_page(db):
    st.header("SQL Viewer")
    st.caption("Local read-only SELECT queries. Include run_id in joins. The row cap limits returned rows, not query cost.")
    if not Path(db).is_file():
        st.info("Generate or import a run first.")
        return
    catalog = database_catalog(db)
    prefix = "utility_sql:"+db
    editor = prefix+":editor"
    if editor not in st.session_state:
        exposure = next((r for r in catalog if r["schema"]=="dali_reality" and r["name"]=="exposure_history"),None)
        st.session_state[editor] = ("SELECT * FROM dali_reality.exposure_history\nORDER BY run_id, patient_id, administered_at;"
                                    if exposure else "SELECT 1 AS example;")

    def load_sql(sql):
        st.session_state[editor]=sql
        st.session_state.pop("last_query",None)

    left,right=st.columns([1,2])
    with left:
        st.subheader("Database schema")
        schemas=sorted({r["schema"] for r in catalog})
        if schemas:
            schema=st.selectbox("Schema",schemas,key=prefix+":schema")
            choices={r["name"]:r for r in catalog if r["schema"]==schema}
            selected=st.selectbox("Table or view",list(choices),key=prefix+":object:"+schema)
            entry=choices[selected]
            st.caption(entry["type"])
            st.dataframe(pd.DataFrame(entry["columns"]),hide_index=True,use_container_width=True)
            st.button("Load table query",key=prefix+":table",on_click=load_sql,args=(table_query(entry),))
        else:
            st.info("No tables or views found in this database.")
    with right:
        examples=example_queries(catalog,active_ids(db))
        choices={r["label"]:r for r in examples if not r["unavailable"]}
        if choices:
            label=st.selectbox("Example query",list(choices),key=prefix+":example")
            st.caption(choices[label]["description"])
            st.button("Load example query",key=prefix+":load",on_click=load_sql,args=(choices[label]["sql"],))
        unavailable=[r for r in examples if r["unavailable"]]
        if unavailable:
            with st.expander("Unavailable example queries"):
                for row in unavailable:
                    st.caption(row["label"]+": "+row["unavailable"])
        sql=st.text_area("SQL",height=220,key=editor)
        limit=int(st.number_input("Maximum returned rows",1,10000,1000,key=prefix+":limit"))
        if st.button("Run query",type="primary",key=prefix+":run"):
            try:
                df,truncated=select_query(db,sql,limit)
                st.session_state["last_query"]=(db,sql,limit,df,truncated)
            except Exception as exc:
                st.session_state.pop("last_query",None)
                st.error(str(exc))
    last=st.session_state.get("last_query")
    if last and last[:3]!=(db,sql,limit):
        st.session_state.pop("last_query",None)
        last=None
    if last:
        st.subheader("Query results")
        st.caption(f"{len(last[3])} rows returned")
        if last[4]:
            st.warning("Result truncated to the selected row limit.")
        table(last[3],"query",prefix+":csv")


def reference_page(db):
    st.header("Reference Data")
    st.caption("Synthetic reference entities and documentation terminology are separate catalogs.")
    ids=active_ids(db)
    prefix="utility_ref:"+db+":"+str(ids["reality"])+":"+str(ids["clinical"])
    entities,bindings=st.tabs(["Synthetic reference entities","Terminology bindings"])
    with entities:
        rows=dataset_registry(db)
        names={r["run_id"]:dataset_label(r) for r in rows}
        options=[None]+list(names)
        run=st.selectbox("Reference catalog source",options,
            index=options.index(ids["reality"]) if ids["reality"] in options else 0,
            format_func=lambda x:names.get(x,"Current local reference files"),
            key=prefix+":reality")
        report=reference_entities(db,run)
        st.caption("Source: "+report["source"])
        for name,records in report["entities"].items():
            st.subheader(name.capitalize())
            table(pd.DataFrame(records),name,prefix+":csv:"+name)
        with st.expander("Catalog provenance"):
            st.json({k:v for k,v in report.items() if k!="entities"})
    with bindings:
        rows=clinical_registry(db)
        names={r["run_id"]:clinical_label(r) for r in rows}
        options=[None]+list(names)
        run=st.selectbox("Terminology catalog source",options,
            index=options.index(ids["clinical"]) if ids["clinical"] in options else 0,
            format_func=lambda x:names.get(x,"Current local reference files"),
            key=prefix+":clinical")
        report=terminology_catalog(db,run)
        catalog=report["catalog"]
        entries=catalog["entries"]
        st.caption(f'{report["source"]} · catalog v{catalog.get("catalog_version","unknown")} · {len(entries)} bindings')
        releases=catalog.get("release_versions",{})
        if not releases or any(v is None for v in releases.values()):
            st.warning("One or more terminology release versions are unpinned. These are local bindings, not an authoritative terminology distribution.")
        systems=sorted({r["system"] for r in entries})
        roles=sorted({r["role"] for r in entries})
        a,b=st.columns(2)
        key=prefix+":term:"+str(run)
        system=a.selectbox("Coding system",[None]+systems,format_func=lambda v:v or "All",key=key+":system")
        role=b.selectbox("Role",[None]+roles,format_func=lambda v:v or "All",key=key+":role")
        search=st.text_input("Search bindings",key=key+":search")
        filtered=filter_terminology(entries,system,role,search)
        table(pd.DataFrame(filtered),"terminology-bindings",key+":csv")
        with st.expander("Catalog provenance"):
            st.json({**{k:v for k,v in report.items() if k!="catalog"},
                     **{k:v for k,v in catalog.items() if k!="entries"}})


def utilities_page(db):
    st.header("Utilities")
    view=st.radio("Utilities workspace",["SQL Viewer","Reference Data"],horizontal=True,key="utilities_view")
    {"SQL Viewer":sql_page,"Reference Data":reference_page}[view](db)
