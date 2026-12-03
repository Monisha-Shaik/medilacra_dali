"""Deterministic attachment of documentation, never raw clinical reality.

Record identities remain stable across variants; new records receive variant-scoped IDs.
All intentional and derived changes are audit data, not clinical chart contents.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import fields
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from .generators import TABLES, EXTENDED_TABLES, snapshot_tables, digest
from .models import (RecordedAllergy, RecordedOrder, RecordedAdministration,
                     RecordedReaction, RecordedOutcome, ClinicalNote, RecordedAllergyV3, RecordedCondition)
from .templates import render

ENGINE_VERSION = "2"
MODELS = dict(zip(TABLES, (RecordedAllergy, RecordedOrder, RecordedAdministration,
                          RecordedReaction, RecordedOutcome, ClinicalNote)))
EXTENDED_MODELS = {**MODELS, "recorded_allergies": RecordedAllergyV3, "recorded_conditions": RecordedCondition}
SUPPORTED_ENGINE_VERSIONS = ("2", "3")


def models_for(schema):
    return EXTENDED_MODELS if schema == 2 else MODELS


CORE = {"documentation_id", "patient_id", "encounter_id", "author_id", "recorded_at", "source_system_id"}
MISSING = object()
OPERATIONS = {"attach", "omit_record", "omit_field", "replace_field", "duplicate_record", "add_record"}
MED_GROUPS = ("recorded_orders", "recorded_administrations", "recorded_outcomes")
ADVERSE_GROUPS = ("recorded_reactions", "recorded_allergies")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def index_records(data, id_key):
    require(isinstance(data, dict), "Invalid documentation snapshot")
    tables = snapshot_tables(data)
    require(set(data) == set(tables) | {"schema_version", id_key}
            and isinstance(data[id_key], str)
            and bool(data[id_key]), "Invalid documentation snapshot")
    index = {}
    for table in tables:
        allowed = {f.name for f in fields(models_for(data['schema_version'])[table])}
        require(isinstance(data[table], list), f"{table} must be a list")
        for row in data[table]:
            require(isinstance(row, dict) and CORE <= set(row) <= allowed,
                    f"Invalid record fields in {table}")
            key = row["documentation_id"]
            require(all(isinstance(row[k], str) and row[k] for k in CORE - {"encounter_id"})
                    and (row["encounter_id"] is None or isinstance(row["encounter_id"], str)),
                    "Invalid core record identity")
            require(key not in index, f"Duplicate documentation ID: {key}")
            require(datetime.fromisoformat(row["recorded_at"]).tzinfo is None, "Invalid recorded timestamp")
            if table == "recorded_allergies":
                details = row.get("reaction_details")
                require(details is None or (isinstance(details, list) and all(isinstance(d, dict)
                        and set(d) <= {"reaction_documentation_id", "manifestation", "severity"} for d in details)),
                        "Invalid allergy reaction details")
            if table == "clinical_notes":
                require(isinstance(row.get("sections"), list) and isinstance(row.get("text"), str),
                        "Invalid clinical note")
                expected_count = 3 if data["schema_version"] == 2 else 2
                require(len(row["sections"]) == expected_count and
                        [s.get("coding", {}).get("code") for s in row["sections"][:2]] == ["10160-0", "48765-2"]
                        and (expected_count == 2 or row["sections"][2].get("title") == "Recorded conditions"),
                        "Unsupported note section layout")
                for section in row["sections"]:
                    require(isinstance(section.get("documentation_ids"), list), "Invalid section references")
            index[key] = (table, row)
    return index


def references(table, row):
    if table == "recorded_administrations":
        yield row, "order_documentation_id", ("recorded_orders",)
    if table in ("recorded_reactions", "recorded_outcomes"):
        yield row, "administration_documentation_id", ("recorded_administrations",)
    if table == "recorded_outcomes":
        yield row, "reaction_documentation_id", ("recorded_reactions",)
    if table == "recorded_allergies":
        for detail in row.get("reaction_details") or []:
            yield detail, "reaction_documentation_id", ("recorded_reactions",)


def validate_references(index):
    for table, row in index.values():
        for owner, field, targets in references(table, row):
            key = owner.get(field)
            if key is not None:
                require(isinstance(key, str) and key in index, f"Unresolved reference: {key}")
                t, target = index[key]
                require(t in targets and row["patient_id"] == target["patient_id"], "Reference type or patient mismatch")
        if table == "clinical_notes":
            for section, types in zip(row["sections"], (MED_GROUPS, ADVERSE_GROUPS, ("recorded_conditions",))):
                ids = section["documentation_ids"]
                require(all(isinstance(k, str) and k in index for k in ids) and len(ids) == len(set(ids)),
                        "Invalid or duplicate note reference")
                for key in ids:
                    t, target = index[key]
                    require(t in types and target["patient_id"] == row["patient_id"]
                            and datetime.fromisoformat(target["recorded_at"]) <= datetime.fromisoformat(row["recorded_at"]),
                            "Note reference type, patient or chronology mismatch")


def path_value(obj, path):
    for part in path.split("."):
        if isinstance(obj, dict) and part in obj:
            obj = obj[part]
        elif isinstance(obj, list) and part.isdigit() and int(part) < len(obj):
            obj = obj[int(part)]
        else:
            return MISSING
    return obj


def same(a, b):
    return a is not MISSING and type(a) is type(b) and a == b


def edit_field(row, path, op):
    require(isinstance(path, str) and path and all(path.split(".")), "Invalid field path")
    parts = path.split(".")
    require(parts[0] not in CORE and parts[0] not in {"text", "sections"},
            "Core identity and note narrative cannot be edited directly")
    parent = row if len(parts) == 1 else path_value(row, ".".join(parts[:-1]))
    key = parts[-1]
    require(isinstance(parent, dict) and key in parent, f"Field not present: {path}")
    if op["operation"] == "omit_field":
        del parent[key]
    else:
        require("value" in op, "replace_field requires value")
        parent[key] = deepcopy(op["value"])


def validate_config(config):
    require(isinstance(config, dict) and set(config) <= {"schema_version", "case_id", "description",
            "default_attachment", "operations"} and config.get("schema_version") == 1
            and isinstance(config.get("case_id"), str) and bool(config["case_id"])
            and config.get("default_attachment") in ("include", "exclude")
            and isinstance(config.get("operations"), list), "Invalid attachment configuration")
    for op in config["operations"]:
        require(isinstance(op, dict) and op.get("operation") in OPERATIONS
                and op.get("entity") in EXTENDED_TABLES, "Invalid attachment operation")
        action = op["operation"]
        allowed = {"operation", "entity"}
        if action == "add_record":
            allowed.add("record")
            require(isinstance(op.get("record"), dict) and "documentation_id" not in op["record"]
                    and op["entity"] != "clinical_notes", "add_record requires a new structured record without ID")
        else:
            allowed |= {"selector", "expected_matches"}
            require(isinstance(op.get("selector"), dict) and all(isinstance(k, str) and k for k in op["selector"])
                    and type(op.get("expected_matches", 1)) is int and op.get("expected_matches", 1) > 0,
                    "Selector and positive expected_matches required")
            if action in ("omit_field", "replace_field"):
                allowed.add("field")
                require(isinstance(op.get("field"), str) and op["entity"] != "clinical_notes",
                        "Field edits require a structured record and field path")
                if action == "replace_field":
                    allowed.add("value")
                    require("value" in op, "Missing replacement value")
            if action == "duplicate_record":
                require(op["entity"] != "clinical_notes", "Duplicate structured records only")
        require(set(op) <= allowed, "Unexpected operation fields")


def attach_documentation(baseline, config, *, _calibrate=False):
    """Return (clinical variant, evaluation-only attachment manifest)."""
    config = deepcopy(config) if not _calibrate else config
    validate_config(config)
    original = index_records(baseline, "documentation_run_id")
    validate_references(original)
    tables = snapshot_tables(baseline)
    require(all(op["entity"] in tables for op in config["operations"]), "Operation targets unavailable snapshot entity")
    version = "3" if baseline["schema_version"] == 2 else ENGINE_VERSION
    baseline_hash, config_hash = digest(baseline), digest(config)
    run = str(uuid5(NAMESPACE_URL, f"dali-attach:{version}:{baseline_hash}:{config_hash}"))
    work = deepcopy(baseline)
    index = index_records(work, "documentation_run_id")
    included = set(index) if config["default_attachment"] == "include" else set()
    audit = []
    additions = {}
    patients = {r['patient_id'] for _, r in original.values()}
    encounters = {r['encounter_id']: r['patient_id'] for _, r in original.values() if r['encounter_id'] is not None}

    def log(phase, action, table, key, before, after, step=None):
        audit.append(dict(phase=phase, operation=action, entity=table, documentation_id=key,
                          before=deepcopy(before), after=deepcopy(after), step=step))

    def new_record(table, row, step, origin=None):
        key = str(uuid5(NAMESPACE_URL, f"{run}:{step}:{origin or 'new'}"))
        require(key not in index, "New identity collision")
        row = deepcopy(row)
        row["documentation_id"] = key
        require(row.get("patient_id") in patients and (row.get("encounter_id") is None or
                encounters.get(row["encounter_id"]) == row["patient_id"]),
                "New record patient/encounter must exist in baseline")
        index[key] = (table, row)
        work[table].append(row)
        included.add(key)
        additions[key] = origin
        log("explicit", config["operations"][step]["operation"], table, key, None, row, step)

    for step, op in enumerate(config["operations"]):
        table, action = op["entity"], op["operation"]
        if action == "add_record":
            new_record(table, op["record"], step)
            continue
        pool = index if action == "attach" else {k: v for k, v in index.items() if k in included}
        matches = [(k, row) for k, (t, row) in sorted(pool.items()) if t == table and
                   all(same(path_value(row, p), v) for p, v in op["selector"].items())]
        if _calibrate:
            require(bool(matches), f"Operation {step + 1}: selector matched zero records; choose another value or remove the operation")
            op["expected_matches"] = len(matches)
        require(len(matches) == op.get("expected_matches", 1),
                f"Operation {step}: expected {op.get('expected_matches', 1)} matches, found {len(matches)}")
        for key, row in matches:
            before = deepcopy(row)
            if action == "duplicate_record":
                new_record(table, row, step, key)
                continue
            if action == "attach":
                was_included = key in included
                included.add(key)
                before = before if was_included else None
            elif action == "omit_record":
                included.remove(key)
            else:
                edit_field(row, op["field"], op)
            log("explicit", action, table, key, before, row if key in included else None, step)

    variant = {"schema_version": baseline["schema_version"], "attachment_run_id": run,
               **{t: [row for row in work[t] if row["documentation_id"] in included] for t in tables}}
    current = index_records(variant, "attachment_run_id")
    # Removing a record removes its pointer, not other independently recorded assertions.
    for key, (table, row) in current.items():
        before = deepcopy(row)
        for owner, field, targets in references(table, row):
            ref = owner.get(field)
            if ref is not None:
                require(isinstance(ref, str) and ref in index, f"Unknown reference: {ref}")
                t, target = index[ref]
                require(t in targets and target["patient_id"] == row["patient_id"], "Reference type or patient mismatch")
                if ref not in current:
                    owner[field] = None
        if before != row:
            log("derived", "clear_unattached_reference", table, key, before, row)

    for key, (table, note) in current.items():
        if table != "clinical_notes":
            continue
        before = deepcopy(note)
        changed = False
        groups = {t: [] for t in tables if t != "clinical_notes"}
        for section, types in zip(note["sections"], (MED_GROUPS, ADVERSE_GROUPS, ("recorded_conditions",))):
            old_ids = list(section["documentation_ids"])
            ids = [k for k in old_ids if k in current]
            for new_id, origin in additions.items():
                if new_id not in current:
                    continue
                t, row = current[new_id]
                eligible = (t in types and row["patient_id"] == note["patient_id"]
                            and datetime.fromisoformat(row["recorded_at"]) <= datetime.fromisoformat(note["recorded_at"]))
                if eligible and (origin in old_ids or (origin is None and
                    (t == "recorded_allergies" or row["encounter_id"] == note["encounter_id"]))):
                    ids.append(new_id)
            section["documentation_ids"] = ids
            changed |= ids != old_ids
            for id_ in ids:
                t, row = current[id_]
                require(t in types and row["patient_id"] == note["patient_id"], "Invalid note membership")
                groups[t].append(row)
                changed |= id_ not in original or row != original[id_][1]
        if changed:
            note["text"] = render(groups)
            log("derived", "synchronize_note", table, key, before, note)
    validate_references(current)
    # Record membership changes from default-exclude as well, including no explicit operation.
    changes = []
    for key in sorted(set(original) | set(current)):
        a, b = original.get(key), current.get(key)
        if a != b:
            changes.append({"entity": (b or a)[0], "documentation_id": key,
                            "before": deepcopy(a[1]) if a else None,
                            "after": deepcopy(b[1]) if b else None})
    evidence = {"schema_version": 1, "attachment_run_id": run,
                "documentation_run_id": baseline["documentation_run_id"],
                "documentation_sha256": baseline_hash, "attachment_sha256": digest(variant),
                "configuration_sha256": config_hash, "configuration": deepcopy(config),
                "engine_version": version, "operations": audit, "changes": changes}
    return variant, evidence
