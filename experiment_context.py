"""Selection scoped to the active clinical source."""
from clinical_context import reconcile_selection
from experiment_registry import experiment_registry


def active_experiment(db, clinical_id):
    import streamlit as st
    active = st.session_state.setdefault("active_experiment_runs", {})
    selected = reconcile_selection(active.get(db), experiment_registry(db), clinical_id)
    active[db] = selected
    return selected


def activate_experiment(db, clinical_id, run):
    import streamlit as st
    if run not in {r["run_id"] for r in experiment_registry(db, clinical_id)}:
        raise ValueError("Experiment is not derived from active clinical dataset")
    st.session_state.setdefault("active_experiment_runs", {})[db] = run
