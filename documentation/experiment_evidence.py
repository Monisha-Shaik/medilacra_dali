"""Version-aware integrity validation, not replay or authenticity certification."""
from uuid import NAMESPACE_URL, uuid5

from .attachment import index_records, validate_references, validate_config, require
from .generators import digest


def validate_attachment_evidence(baseline, variant, evidence, reality):
    original = index_records(baseline, "documentation_run_id")
    current = index_records(variant, "attachment_run_id")
    validate_references(original)
    validate_references(current)
    config = evidence["configuration"]
    validate_config(config)
    version = evidence["engine_version"]
    require(version in ("1", "2", "3") and evidence["schema_version"] == 1
            and baseline["schema_version"] == variant["schema_version"]
            and (version == "3") == (baseline["schema_version"] == 2),
            "Unsupported attachment evidence version")
    source_hash, cfg_hash = digest(baseline), digest(config)
    run = str(uuid5(NAMESPACE_URL, f"dali-attach:{version}:{source_hash}:{cfg_hash}"))
    require(evidence["documentation_run_id"] == baseline["documentation_run_id"]
            and evidence["documentation_sha256"] == source_hash
            and evidence["configuration_sha256"] == cfg_hash
            and evidence["attachment_sha256"] == digest(variant)
            and evidence["attachment_run_id"] == variant["attachment_run_id"] == run,
            "Attachment identity or checksum mismatch")
    expected = []
    for key in sorted(set(original) | set(current)):
        a,b = original.get(key),current.get(key)
        if a != b:
            expected.append({"entity":(b or a)[0],"documentation_id":key,
                             "before":a[1] if a else None,"after":b[1] if b else None})
    require(evidence["changes"] == expected, "Stored mutation differences do not match snapshots")
    patients = {r["patient_id"] for r in reality["patients"]}
    encounters = {r["encounter_id"]:r["patient_id"] for r in reality["encounters"]}
    for _,row in current.values():
        require(row["patient_id"] in patients and (row["encounter_id"] is None or
                encounters.get(row["encounter_id"]) == row["patient_id"]),
                "Attachment patient/encounter not in source run")
    # Reconcile the stored audit as a membership/content chain, without invoking
    # any historical clinical renderer or inferring missing clinical information.
    state = dict(original) if config["default_attachment"] == "include" else {}
    counts = [0]*len(config["operations"])
    last_step = -1
    derived = False
    require(isinstance(evidence["operations"],list),"Invalid mutation audit")
    for event in evidence["operations"]:
        step = event["step"]
        require(event["phase"] in ("explicit","derived"),"Invalid mutation phase")
        require(event["entity"] in baseline and isinstance(event["documentation_id"],str),
                "Invalid mutation identity")
        for record in (event["before"],event["after"]):
            require(record is None or record.get("documentation_id")==event["documentation_id"],
                    "Mutation audit record identity mismatch")
        key, table = event["documentation_id"], event["entity"]
        before, after = event["before"], event["after"]
        require(state.get(key) == ((table, before) if before is not None else None),
                "Mutation audit before record does not match preceding state")
        if after is None:
            state.pop(key, None)
        else:
            state[key] = (table, after)
        if event["phase"] == "explicit":
            require(not derived and type(step) is int and last_step <= step < len(counts) and step >= 0,
                    "Invalid mutation operation order")
            op = config["operations"][step]
            require(event["operation"]==op["operation"] and event["entity"]==op["entity"],
                    "Mutation audit configuration mismatch")
            counts[step]+=1
            last_step=step
        else:
            derived=True
            require(step is None and event["operation"] in ("clear_unattached_reference","synchronize_note"),
                    "Invalid derived operation")
    require(counts==[1 if op["operation"]=="add_record" else op.get("expected_matches",1)
                     for op in config["operations"]],"Mutation audit match counts differ")
    require(state == current, "Stored mutation audit does not reconcile to attached snapshot")
