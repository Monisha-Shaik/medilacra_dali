"""Pure configuration and preview helpers. The attachment engine is the sole executor."""
from copy import deepcopy
import json
from pathlib import Path

from .attachment import attach_documentation, CORE, require
from .generators import snapshot_tables, digest

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config/attachment"
PRESETS = {"Control": "control", "Missing reaction": "missing_reaction",
           "Missing outcome": "missing_outcome", "Missing onset": "missing_onset",
           "Missing verification": "missing_verification", "Duplicate allergy": "duplicate_allergy",
           "Conflicting code": "conflicting_code"}


def preset_config(name):
    if name == "Custom":
        return {"schema_version": 1, "case_id": "custom", "default_attachment": "include", "operations": []}
    return json.loads((CONFIG_DIR / (PRESETS[name] + ".json")).read_text(encoding="utf-8"))


def scalar_fields(rows):
    """Field paths and type-preserving values; omit compound values from selectors."""
    result = {}
    def walk(value, prefix):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from walk(child, prefix + "." + key if prefix else key)
        elif value is None or type(value) in (str, int, float, bool):
            yield prefix, value
    for row in rows:
        for path, value in walk(row, ""):
            values = result.setdefault(path, [])
            if not any(type(v) is type(value) and v == value for v in values):
                values.append(value)
    return dict(sorted(result.items()))


def preview_experiment(baseline, proposed):
    """Calibrate sequential matches, then strictly replay the final configuration.

    The first pass cannot be persisted: generated IDs depend on configuration
    hash. Strict replay guarantees that the approved configuration is executable
    with its final deterministic IDs. Selectors dependent on provisional IDs fail.
    """
    approved = deepcopy(proposed)
    attach_documentation(baseline, approved, _calibrate=True)
    variant, evidence = attach_documentation(baseline, approved)
    matches = [{"step": i + 1, "operation": op["operation"], "entity": op["entity"],
                "matches": 1 if op["operation"] == "add_record" else op["expected_matches"]}
               for i, op in enumerate(approved["operations"])]
    return {"source_sha256": digest(baseline), "proposed_sha256": digest(proposed),
            "configuration": approved, "variant": variant, "evidence": evidence, "matches": matches}


def apply_preview(db, source, proposed, preview):
    """Require current source/configuration and exact replay before persistence."""
    from storage_documentation import export_documentation, persist_attachment
    baseline, _ = export_documentation(source, db)
    require(preview["source_sha256"] == digest(baseline) and
            preview["proposed_sha256"] == digest(proposed), "Preview is stale; preview again")
    cfg = preview["configuration"]
    require(attach_documentation(baseline, cfg) == (preview["variant"], preview["evidence"]),
            "Preview no longer matches execution")
    return persist_attachment(source, cfg, db)


def change_kind(change):
    return "Added" if change["before"] is None else "Removed" if change["after"] is None else "Modified"


def comparison_counts(baseline, evidence):
    counts = {k: 0 for k in ("Added", "Removed", "Modified", "Unchanged")}
    for change in evidence["changes"]:
        counts[change_kind(change)] += 1
    counts["Unchanged"] = sum(len(baseline[t]) for t in snapshot_tables(baseline)) - counts["Removed"] - counts["Modified"]
    return counts


def _semantic_config(config):
    return (config.get("default_attachment"),
            [{k:v for k,v in op.items() if k!="expected_matches"} for op in config.get("operations",[])])


def configuration_label(config):
    for name, stem in PRESETS.items():
        if config.get("case_id")==stem.replace("_","-") and _semantic_config(config)==_semantic_config(preset_config(name)):
            return name
    if config.get("case_id")=="mislabeled-nonallergic-reaction" and config.get("default_attachment")=="include":
        ops=config.get("operations",[])
        if not ops or (len(ops)==1 and ops[0].get("operation")=="add_record"
                       and ops[0].get("entity")=="recorded_allergies"):
            return "Misclassified reaction"
    return "Custom"


def custom_config(config):
    result=deepcopy(config)
    result["case_id"]="custom"
    result["description"]="User-defined information changes"
    return result


def _human_value(value):
    if isinstance(value,str):
        return {"no_reaction":"No reaction","nonallergic_reaction":"Nonallergic reaction",
                "allergic_reaction":"Allergic reaction"}.get(value,value)
    return json.dumps(value,ensure_ascii=False,sort_keys=True)


def describe_operation(op):
    from .chart import LABELS
    entity=LABELS.get(op.get("entity"),op.get("entity","records")).lower()
    action=op.get("operation")
    field=op.get("field","").replace("_"," ").replace("."," / ")
    selector=op.get("selector",{})
    where=(" where "+" and ".join(f"{p.replace('_',' ').replace('.',' / ')} = {_human_value(v)}"
                                  for p,v in selector.items())) if selector else " (all matching records)"
    if action=="add_record":
        record=op.get("record",{})
        substance=record.get("substance")
        detail=" for "+str(substance.get("display",substance.get("code",""))) if isinstance(substance,dict) else ""
        return f"Add {entity}{detail} to patient {record.get('patient_id','not specified')}."
    if action=="omit_field":
        return f"Remove {field} from {entity}{where}."
    if action=="replace_field":
        return f"Replace {field} with {_human_value(op.get('value'))} in {entity}{where}."
    verb={"omit_record":"Remove","duplicate_record":"Duplicate","attach":"Include"}.get(action,str(action))
    return f"{verb} {entity}{where}."


def changed_fields(change):
    """Research-only field diff, distinguishing omitted fields from explicit nulls."""
    before,after=change.get("before"),change.get("after")
    if before is None or after is None:
        return []
    return [(key,_human_value(before[key]) if key in before else "(field absent)",
                 _human_value(after[key]) if key in after else "(field absent)")
            for key in sorted(set(before)|set(after))
            if key not in before or key not in after or
               type(before[key]) is not type(after[key]) or before[key]!=after[key]]
