"""Thin Streamlit UI for the existing attachment engine."""
from copy import deepcopy
import json

import pandas as pd
import streamlit as st

from dataset_registry import dataset_registry
from reality_workbench import choose_dataset, active_reality, activate
from clinical_registry import clinical_registry, clinical_name
from clinical_context import active_clinical, activate_clinical
from experiment_registry import (experiment_registry, experiment_name, experiment_label,
                                 save_experiment_name)
from experiment_context import active_experiment, activate_experiment
from storage_documentation import export_documentation, export_attachment
from .attachment import CORE
from .cases import mislabeled_reaction_config
from .chart import LABELS
from .chart_ui import chart_review
from .clinical_workspace import choose_clinical
from .experiments import (PRESETS, preset_config, scalar_fields, preview_experiment,
                          apply_preview, comparison_counts, change_kind)
from .generators import TABLES, digest


def choose_experiment(db, source, purpose):
    rows = experiment_registry(db, source)
    selected = active_experiment(db, source)
    if not rows:
        st.info("No saved experiments for this clinical dataset.")
        return None
    labels = {r["run_id"]: experiment_label(r) for r in rows}
    key = f"experiment_select:{db}:{source}:{purpose}"
    if st.session_state.get(key) != selected:
        st.session_state[key] = selected
    return st.selectbox("Experiment", list(labels), format_func=labels.get, key=key,
        on_change=lambda: activate_experiment(db, source, st.session_state[key]))


def sidebar_experiment(db):
    reality = active_reality(db, dataset_registry(db))
    source = active_clinical(db, reality)
    state_config((db, reality, source))
    run = active_experiment(db, source)
    st.caption("Active experiment")
    if run:
        row = next(r for r in experiment_registry(db, source) if r["run_id"] == run)
        st.write(experiment_name(row))
        st.caption(f"{row['record_count']} records · {row['changed_count']} changes")
    else:
        st.write("None selected")


def state_config(scope, config=None):
    state = st.session_state
    if config is not None:
        state["experiment_draft"] = deepcopy(config)
        state["experiment_revision"] = state.get("experiment_revision", 0) + 1
        state.pop("experiment_preview", None)
    if state.get("experiment_scope") != scope:
        state["experiment_scope"] = scope
        state["experiment_draft"] = preset_config("Control")
        state["experiment_revision"] = state.get("experiment_revision", 0) + 1
        state.pop("experiment_preview", None)
    return state["experiment_draft"]


def guided_add(baseline, evidence, key):
    reactions = {r["documentation_id"]: r for r in baseline["recorded_reactions"]
                 if r.get("classification") == "nonallergic_reaction"}
    ingredients = {e["code"]: {k: e[k] for k in ("system", "code", "display")}
                   for e in evidence["terminology_catalog"]["entries"] if e["role"] == "ingredient"}
    if not reactions or not ingredients:
        st.info("No recorded nonallergic reaction or ingredient available for this operation.")
        return None
    reaction = st.selectbox("Nonallergic reaction", list(reactions), key=key+":reaction",
        format_func=lambda k: reactions[k]["patient_id"]+" · "+reactions[k]["medication"]["display"])
    ingredient = st.selectbox("Asserted ingredient", list(ingredients), key=key+":ingredient",
                              format_func=lambda k: ingredients[k]["display"])
    return mislabeled_reaction_config(baseline, reaction, ingredients[ingredient])["operations"][0]


def select_value(label, values, key, default=None):
    options = [json.dumps(v, ensure_ascii=False, sort_keys=True) for v in values]
    target = json.dumps(default, ensure_ascii=False, sort_keys=True)
    choice = st.selectbox(label, options, index=options.index(target) if target in options else 0, key=key)
    return json.loads(choice)


def replacement_input(value, key):
    if type(value) is bool:
        return st.checkbox("Replacement", value=value, key=key)
    if type(value) in (int, float):
        return st.number_input("Replacement", value=value, key=key)
    if isinstance(value, str):
        return st.text_input("Replacement", value=value, key=key)
    return json.loads(st.text_input("Replacement (JSON)", json.dumps(value), key=key))


def operation_editor(baseline, evidence, existing, key):
    existing = existing or {}
    actions = ["omit_record", "omit_field", "replace_field", "duplicate_record", "attach", "add_record"]
    action = st.selectbox("Operation", actions, index=actions.index(existing.get("operation", actions[0])), key=key+":action")
    if action == "add_record":
        return guided_add(baseline, evidence, key)
    entities = [t for t in TABLES if action in ("omit_record", "attach") or t != "clinical_notes"]
    entity = st.selectbox("Record type", entities, format_func=LABELS.get,
        index=entities.index(existing["entity"]) if existing.get("entity") in entities else 0,
        key=key+":entity:"+action)
    fields = scalar_fields(baseline[entity])
    if not fields:
        st.info("No available records of this type.")
        return None
    selector = existing.get("selector", {})
    default_field = next(iter(selector), None)
    options = list(fields)
    field = st.selectbox("Selector field", options,
        index=options.index(default_field) if default_field in options else 0, key=key+":selector:"+entity)
    value = select_value("Equals", fields[field], key+":value:"+entity+":"+field, selector.get(field))
    op = {"entity": entity, "operation": action, "selector": {field: value}}
    if action in ("omit_field", "replace_field"):
        # Include editable top-level compound fields for omission, but not identity or narrative.
        edit = dict(fields)
        for row in baseline[entity]:
            for k,v in row.items():
                edit.setdefault(k, [v])
        paths = [p for p in sorted(edit) if p.split(".")[0] not in CORE | {"text", "sections"}]
        if not paths:
            st.info("No editable fields.")
            return None
        target = st.selectbox("Field to edit", paths,
            index=paths.index(existing["field"]) if existing.get("field") in paths else 0,
            key=key+":edit:"+entity)
        op["field"] = target
        if action == "replace_field":
            op["value"] = replacement_input(existing.get("value", edit[target][0]),
                                            key+":replacement:"+entity+":"+target)
    return op


def configure(db, source, scope):
    baseline, evidence = export_documentation(source, db)
    if evidence["generator_version"] == "1":
        st.warning("Legacy baseline: affected notes use the current renderer.")
    cfg = state_config(scope)
    rev = str(st.session_state["experiment_revision"])
    key = "exp:"+db+":"+source+":"+rev
    row = next(r for r in clinical_registry(db) if r["run_id"] == source)
    name = st.text_input("Experiment name", (clinical_name(row)[:107]+" · Experiment"),
                         max_chars=120, key="exp_name:"+db+":"+source)
    presets = list(PRESETS) + ["Misclassified reaction", "Custom"]
    selected = next((label for label, stem in PRESETS.items()
                     if stem.replace("_","-")==cfg["case_id"]), None)
    selected = selected or ("Misclassified reaction" if cfg["case_id"]=="mislabeled-nonallergic-reaction" else "Custom")
    preset = st.selectbox("Configuration", presets, index=presets.index(selected), key=key+":preset")
    if preset == "Misclassified reaction":
        op = guided_add(baseline, evidence, key+":preset_add")
        candidate = preset_config("Custom")
        candidate["case_id"] = "mislabeled-nonallergic-reaction"
        if op:
            candidate["operations"] = [op]
    else:
        candidate = preset_config(preset)
    if st.button("Load configuration", key=key+":load", disabled=preset=="Misclassified reaction" and not op):
        state_config(scope, candidate)
        st.rerun()
    st.caption("Editing: "+cfg["case_id"]+" · Load to replace the current operations. Preview recalculates match counts for this population.")
    mode = st.radio("Configuration editor", ["Manual controls", "Advanced JSON"], horizontal=True, key=key+":mode")
    if mode == "Advanced JSON":
        raw = st.text_area("Attachment configuration JSON", json.dumps(cfg, indent=2), height=360, key=key+":json")
        try:
            proposed = json.loads(raw)
        except ValueError as exc:
            st.session_state.pop("experiment_preview", None)
            st.warning(str(exc))
            return
        if st.button("Load JSON into manual controls", key=key+":loadjson"):
            from .attachment import validate_config
            validate_config(proposed)
            state_config(scope, proposed)
            st.rerun()
    else:
        proposed = deepcopy(cfg)
        proposed["default_attachment"] = st.selectbox("Default attachment", ["include", "exclude"],
            index=0 if cfg["default_attachment"] == "include" else 1, key=key+":default")
        ops = proposed["operations"]
        if ops:
            st.dataframe(pd.DataFrame([{"Step":i+1, "Operation":o["operation"], "Entity":LABELS[o["entity"]],
                "Selector":json.dumps(o.get("selector",{})), "Field":o.get("field","")} for i,o in enumerate(ops)]),
                hide_index=True)
        position = st.selectbox("Edit operation", [None]+list(range(len(ops))),
                                format_func=lambda x: "New operation" if x is None else f"Operation {x+1}", key=key+":position")
        new = operation_editor(baseline, evidence, ops[position] if position is not None else None,
                               key+":op:"+str(position))
        if st.button("Add operation" if position is None else "Save operation", disabled=new is None, key=key+":saveop"):
            if position is None:
                ops.append(new)
            else:
                ops[position] = new
            state_config(scope, proposed)
            st.rerun()
        if position is not None:
            a,b,c = st.columns(3)
            if a.button("Remove", key=key+":remove"):
                ops.pop(position)
                state_config(scope, proposed)
                st.rerun()
            if b.button("Move up", disabled=position==0, key=key+":up"):
                ops[position-1],ops[position] = ops[position],ops[position-1]
                state_config(scope, proposed)
                st.rerun()
            if c.button("Move down", disabled=position==len(ops)-1, key=key+":down"):
                ops[position+1],ops[position] = ops[position],ops[position+1]
                state_config(scope, proposed)
                st.rerun()
    if st.button("Preview experiment", type="primary", key=key+":preview"):
        st.session_state.pop("experiment_preview", None)
        try:
            st.session_state["experiment_preview"] = preview_experiment(baseline, proposed)
        except (ValueError, KeyError, TypeError) as exc:
            st.warning(f"Cannot preview: {exc}")
    preview = st.session_state.get("experiment_preview")
    if not preview:
        return
    if preview["source_sha256"] != digest(baseline) or preview["proposed_sha256"] != digest(proposed):
        st.session_state.pop("experiment_preview", None)
        st.info("Configuration or source changed. Preview again.")
        return
    ev = preview["evidence"]
    a,b,c,d = st.columns(4)
    a.metric("Baseline records", sum(len(baseline[t]) for t in TABLES))
    b.metric("Experimental records", sum(len(preview["variant"][t]) for t in TABLES))
    c.metric("Explicit changes", sum(o["phase"]=="explicit" for o in ev["operations"]))
    d.metric("Derived changes", sum(o["phase"]=="derived" for o in ev["operations"]))
    if preview["matches"]:
        st.dataframe(pd.DataFrame(preview["matches"]), hide_index=True)
    else:
        st.info("Control: no operations.")
    st.caption("Reference integrity validated. Nothing persisted by preview.")
    with st.expander("Exact approved configuration and changes"):
        st.json(preview["configuration"])
        st.json(ev["changes"])
        st.json(ev["operations"])
    if st.button("Apply approved experiment", type="primary", key=key+":apply"):
        result = apply_preview(db, source, proposed, preview)
        activate_experiment(db, source, result["run_id"])
        save_experiment_name(db, result["run_id"], name)
        st.success("Persisted attachment run "+result["run_id"])
        st.session_state.pop("experiment_preview", None)


def compare(db, source):
    run = choose_experiment(db, source, "compare")
    if not run:
        return
    baseline, _ = export_documentation(source, db)
    variant, ev = export_attachment(run, db)
    clinical, structured = st.tabs(["Clinical comparison", "Structured differences"])
    with clinical:
        patients = sorted({r["patient_id"] for snap in (baseline, variant) for t in TABLES for r in snap[t]})
        if patients:
            patient = st.selectbox("Patient", patients, key="compare_patient:"+run)
            a,b = st.columns(2)
            with a:
                st.subheader("Baseline")
                chart_review(baseline, "baseline:"+run, patient=patient, history_only=True)
            with b:
                st.subheader("Experiment")
                chart_review(variant, "variant:"+run, patient=patient, history_only=True)
        else:
            st.info("No recorded patients.")
    with structured:
        cols = st.columns(4)
        for col,(label,value) in zip(cols,comparison_counts(baseline, ev).items()):
            col.metric(label,value)
        st.dataframe(pd.DataFrame([{"Entity":LABELS[t],"Baseline":len(baseline[t]),"Experimental":len(variant[t])}
                                   for t in TABLES]),hide_index=True)
        if not ev["changes"]:
            st.success("Control: all record contents and memberships unchanged.")
        else:
            patients = sorted({(c["after"] or c["before"])["patient_id"] for c in ev["changes"]})
            p = st.selectbox("Changed patient", [None]+patients, format_func=lambda x:x or "All", key="diff_p:"+run)
            t = st.selectbox("Changed entity", [None]+list(TABLES), format_func=lambda x:LABELS.get(x,"All"), key="diff_t:"+run)
            kind = st.selectbox("Change type", ["All","Added","Removed","Modified"], key="diff_k:"+run)
            changes = {c["documentation_id"]:c for c in ev["changes"]
                       if (p is None or (c["after"] or c["before"])["patient_id"]==p)
                       and (t is None or c["entity"]==t) and (kind=="All" or change_kind(c)==kind)}
            if changes:
                selected = st.selectbox("Changed record", list(changes),
                    format_func=lambda k: LABELS[changes[k]["entity"]]+" · "+k, key="diff_r:"+run)
                a,b = st.columns(2)
                for col,label,record in ((a,"Before",changes[selected]["before"]),(b,"After",changes[selected]["after"])):
                    with col:
                        st.subheader(label)
                        if record is None:
                            st.info("Record not attached")
                        else:
                            st.json(record)
            else:
                st.info("No matching changes.")
        with st.expander("Evaluation-only mutation log"):
            st.json(ev["operations"])


def saved(db, source, scope):
    run = choose_experiment(db, source, "saved") if source else None
    if run:
        row = next(r for r in experiment_registry(db, source) if r["run_id"]==run)
        _, ev = export_attachment(run,db)
        st.caption(experiment_label(row))
        with st.form("experiment_rename:"+db+":"+run):
            name = st.text_input("Experiment name", row["display_name"] or "", max_chars=120,
                                 placeholder=experiment_name(row))
            if st.form_submit_button("Save name"):
                save_experiment_name(db,run,name)
                st.rerun()
        clinical = next(r for r in clinical_registry(db) if r["run_id"]==source)
        st.caption("Source: "+clinical_name(clinical)+" · v"+str(clinical["generator_version"])+
                   " · Imported: "+str(row["imported_at"]))
        with st.expander("Provenance"):
            st.json({k:v for k,v in ev.items() if k not in ("operations","changes")})
        def load():
            state_config(scope,ev["configuration"])
            st.session_state["experiment_view"]="Configure"
        st.button("Load configuration into Configure", on_click=load)
        # Package controls are kept separate from configuration and comparison.
        from .experiment_packages import package_controls
        package_controls(db, row)
    from .experiment_packages import import_controls
    import_controls(db)


def experiment_page(db):
    st.header("Experiments")
    st.caption("Configure independent documentation variants. Reality and source records remain unchanged.")
    view = st.radio("Experiment workspace", ["Configure","Compare","Datasets"],horizontal=True,key="experiment_view")
    rows = dataset_registry(db)
    reality = choose_dataset(db,rows,"experiments") if rows else None
    source = choose_clinical(db,reality,"experiments") if reality else None
    scope = (db,reality,source)
    state_config(scope)
    active_experiment(db,source)
    if view=="Datasets":
        saved(db,source,scope)
    elif source:
        if view=="Configure":
            configure(db,source,scope)
        else:
            compare(db,source)
    else:
        st.info("Generate or import a clinical dataset first, or restore an experiment in Datasets.")
