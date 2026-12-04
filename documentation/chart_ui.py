"""Shared two-tab chart review for clinical snapshots."""
from contextlib import nullcontext
import pandas as pd
import streamlit as st
from .chart import LABELS, chart_history, patient_records, display, coding
from storage_dali import canonical_json


def narrative_presentation(note):
    """Display-only correction; preserve canonical note text and exported evidence."""
    text = display(note, "text")
    return "\n".join(
        line[:-1] if line.startswith("Label: ") and line.endswith("original reaction is unknown..") else line
        for line in text.split("\n"))


def record_table(rows, fields):
    if rows:
        st.dataframe(pd.DataFrame([{label: formatter(r, key) for label, key, formatter in fields}
                                   for r in rows]), hide_index=True, use_container_width=True)


def chart_review(snapshot, key, context=None, *, patient=None, history_only=False):
    context = context or {"patients": {}, "encounters": {}}
    patients = sorted({r["patient_id"] for t in LABELS if t in snapshot for r in snapshot[t]})
    if not patients and patient is None:
        st.info("No clinical records available.")
        return
    def patient_label(p):
        name = context["patients"].get(p, {}).get("patient_name")
        return f"{name} · {p}" if name else p
    if patient is None:
        patient = st.selectbox("Patient", patients, format_func=patient_label, key=key+":patient")
    dem = context["patients"].get(patient, {})
    st.subheader(patient_label(patient))
    if dem:
        st.caption(f"Date of birth: {display(dem, 'date_of_birth')} · Sex: {display(dem, 'sex')} · Gender: {display(dem, 'gender')}")
        st.caption("Demographic and visit display context only; clinical assertions below come from the selected chart.")
    history, structured = (nullcontext(), None) if history_only else st.tabs(["Clinical history", "Structured data"])
    rows = patient_records(snapshot, patient)
    with history:
        allergies, meds, visits, admins = chart_history(snapshot, patient)
        st.markdown("**Allergies and adverse reactions**")
        if not allergies:
            st.info("No allergy labels available in this chart. This does not establish absence of allergy.")
        else:
            if history_only:
                # Narrow comparison columns: all allergy fields visible without scrolling.
                for allergy in allergies:
                    with st.container(border=True):
                        st.markdown("**"+coding(allergy,"substance")+"**")
                        for label,key_ in (("Type","asserted_type"),("Clinical status","clinical_status"),
                                          ("Verification","verification_status"),("Criticality","criticality"),("Onset","onset_at"),
                                          ("Recorded","recorded_at")):
                            st.write(label+": "+display(allergy,key_))
                        reaction = "; ".join(f"{coding(d,'manifestation')} ({display(d,'severity')})"
                            for d in (allergy.get("reaction_details") or []) if isinstance(d,dict))
                        st.write("Reaction history: "+(allergy.get("reaction_uncertainty") or reaction or "Not recorded"))
            else:
                st.dataframe(pd.DataFrame([{
                    "Substance": coding(a, "substance"), "Type": display(a, "asserted_type"),
                    "Clinical status": display(a, "clinical_status"), "Verification": display(a, "verification_status"),
                    "Criticality": display(a, "criticality"), "Onset": display(a, "onset_at"), "Recorded": display(a, "recorded_at"),
                    "Reaction history": a.get("reaction_uncertainty") or "; ".join(f"{coding(d, 'manifestation')} ({display(d, 'severity')})"
                        for d in (a.get("reaction_details") or []) if isinstance(d, dict)) or "Not recorded",
                } for a in allergies]), hide_index=True, use_container_width=True)
        st.markdown("**Medication history**")
        if meds:
            st.dataframe(pd.DataFrame(meds), hide_index=True, use_container_width=True)
        else:
            st.info("No medication orders or administrations available.")
        st.markdown("**Longitudinal clinical history**")
        def date_key(item):
            visit, groups = item
            return context["encounters"].get(visit, {}).get("admit_datetime") or min(
                r["recorded_at"] for records in groups.values() for r in records)
        for visit, groups in sorted(visits.items(), key=date_key, reverse=True):
            meta = context["encounters"].get(visit, {})
            title = (f"{meta['admit_datetime']} · {meta['patient_class']}" if meta else
                     f"Encounter {visit}" if visit else "Unlinked clinical observations")
            with st.container(border=True):
                st.markdown("**" + title + "**")
                if meta:
                    st.caption("Discharge: " + meta["discharge_datetime"])
                for t, fields in (
                    ("recorded_conditions", [("Condition","condition",coding),("Clinical status","clinical_status",display),("Verification","verification_status",display),("Source","information_source",display),("Recorded","recorded_at",display)]),
                    ("recorded_orders", [("Medication","medication",coding),("Ordered","ordered_at",display),("Dose","dose",display),("Unit","dose_unit",coding),("Status","status",display)]),
                    ("recorded_administrations", [("Medication","medication",coding),("Administered","administered_at",display),("Dose","dose",display),("Unit","dose_unit",coding),("Actor","administering_actor_type",display)]),
                    ("recorded_reactions", [("Medication","medication",coding),("Manifestation","manifestation",coding),("Classification","classification",display),("Severity","severity",display),("Onset","onset_at",display),("Resolved","resolved_at",display),("Source","information_source",display),("Recorded","recorded_at",display)]),
                ):
                    if groups.get(t):
                        st.caption(LABELS[t])
                        record_table(groups[t], fields)
                outcomes = groups.get("recorded_outcomes", [])
                if outcomes:
                    st.caption("Exposure outcomes")
                    st.dataframe(pd.DataFrame([{
                        "Medication": coding(admins.get(o.get("administration_documentation_id"), {}), "medication"),
                        "Outcome": ("No reaction within recorded window" if o.get("outcome_type") == "no_reaction"
                                    else display(o, "outcome_type")),
                        "Start": display(o, "observation_start_at"), "End": display(o, "observation_end_at"),
                        "Source": display(o, "information_source"), "Recorded": display(o, "recorded_at"),
                    } for o in outcomes]), hide_index=True, use_container_width=True)
                covered = {o.get("administration_documentation_id") for o in outcomes}
                for a in groups.get("recorded_administrations", []):
                    if a["documentation_id"] not in covered:
                        st.caption(f"{coding(a, 'medication')}: no linked outcome record available.")
                if any(r.get("encounter_id") != visit for r in groups.get("recorded_reactions", []) + outcomes):
                    st.caption("Follow-up grouped by linked exposure; original encounter attribution and recorded times are preserved.")
                for note in groups.get("clinical_notes", []):
                    with st.expander(f"Clinical note · recorded {note['recorded_at']}"):
                        st.text(narrative_presentation(note))
    if history_only:
        return
    with structured:
        entity = st.selectbox("Record type", list(rows), format_func=LABELS.get, key=key+":entity")
        records = rows[entity]
        encounter_ids = sorted({r["encounter_id"] for r in records if r.get("encounter_id")})
        enc = st.selectbox("Recorded encounter", [None, "unlinked"] + encounter_ids,
                          format_func=lambda x: "All" if x is None else "Unlinked" if x == "unlinked" else x,
                          key=key+":enc:"+entity)
        records = [r for r in records if enc is None or (enc == "unlinked" and r.get("encounter_id") is None)
                   or r.get("encounter_id") == enc]
        if not records:
            st.info("No matching records.")
        else:
            st.dataframe(pd.DataFrame([{k: canonical_json(v) if isinstance(v, (dict,list)) else v
                                        for k,v in r.items()} for r in records]),
                         hide_index=True, use_container_width=True)
            ids = {r["documentation_id"]: r for r in records}
            selected = st.selectbox("Record JSON", list(ids), key=key+":record:"+entity+":"+str(enc))
            st.json(ids[selected])
