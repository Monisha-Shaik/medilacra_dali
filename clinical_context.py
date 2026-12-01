"""Pure lineage selection, plus Streamlit session adapters."""
from clinical_registry import clinical_registry


def reconcile_selection(selected, rows, reality_id):
    eligible = [r["run_id"] for r in rows if r["source_run_id"] == reality_id]
    return selected if selected in eligible else (eligible[0] if eligible else None)


def active_clinical(db, reality_id):
    import streamlit as st
    active = st.session_state.setdefault("active_clinical_runs", {})
    selected = reconcile_selection(active.get(db), clinical_registry(db), reality_id)
    active[db] = selected
    return selected


def activate_clinical(db, reality_id, run):
    import streamlit as st
    if run not in {r["run_id"] for r in clinical_registry(db, reality_id)}:
        raise ValueError("Clinical dataset is not derived from active reality")
    st.session_state.setdefault("active_clinical_runs", {})[db] = run
