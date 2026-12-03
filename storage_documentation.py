"""Append-only documentation/attachment persistence using the existing DuckDB lock.

Clinical payloads and evaluation evidence occupy separate logical schemas.
This is local research storage, not an access-control boundary.
"""
import json
from pathlib import Path

from documentation.attachment import attach_documentation, index_records, validate_references, require
from documentation.generators import snapshot_tables, digest
from storage_dali import canonical_json, export_snapshot, TABLES as REALITY_TABLES
from utils.db import get_db_path, reader, writer

SCHEMAS = {"documentation": "dali_documentation", "attachment": "dali_experiment"}
EVIDENCE_SCHEMA = "dali_evidence"


def _db(db_path):
    return str(db_path) if db_path is not None else get_db_path()


def _schema(con, name):
    catalog = con.execute("SELECT current_database()").fetchone()[0]
    require(catalog.lower() not in {*SCHEMAS.values(), EVIDENCE_SCHEMA, "dali_reality"},
            "Reserved DALI schema name cannot be used as database filename")
    return '"' + catalog.replace('"', '""') + '".' + name


def _exists(con, name, table):
    return bool(con.execute("""SELECT count(*) FROM information_schema.tables
        WHERE table_catalog=current_database() AND table_schema=? AND table_name=?""",
        [name, table]).fetchone()[0])


def _create(con, kind):
    schema = _schema(con, SCHEMAS[kind])
    ev = _schema(con, EVIDENCE_SCHEMA)
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {ev}")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.runs (
        run_id TEXT PRIMARY KEY, source_run_id TEXT NOT NULL,
        snapshot_sha256 TEXT NOT NULL, evidence_sha256 TEXT NOT NULL,
        case_id TEXT, snapshot JSON NOT NULL,
        imported_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP)""")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.records (
        run_id TEXT NOT NULL, entity TEXT NOT NULL, documentation_id TEXT NOT NULL,
        patient_id TEXT NOT NULL, encounter_id TEXT, payload JSON NOT NULL,
        PRIMARY KEY (run_id, documentation_id),
        FOREIGN KEY (run_id) REFERENCES runs(run_id))""")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {ev}.manifests (
        kind TEXT NOT NULL, run_id TEXT NOT NULL, payload JSON NOT NULL,
        PRIMARY KEY (kind, run_id))""")
    return schema, ev


def validate_baseline(baseline, evidence, reality):
    idx = index_records(baseline, "documentation_run_id")
    validate_references(idx)
    run = baseline["documentation_run_id"]
    require(evidence["schema_version"] == 1 and evidence["documentation_run_id"] == run
            and evidence["documentation_sha256"] == digest(baseline)
            and evidence["reality_sha256"] == digest(reality)
            and evidence["terminology_sha256"] == digest(evidence["terminology_catalog"]),
            "Documentation evidence checksum or identity mismatch")
    version = evidence["generator_version"]
    require(version in ("1", "2", "3") and (version == "3") == (baseline["schema_version"] == 2),
            "Documentation schema and generator version mismatch")
    if version == "3":
        from documentation.extended import extended_identity
        require(digest(evidence["assertion_profile"]) == evidence["assertion_profile_sha256"]
                and run == extended_identity(evidence["reality_sha256"], evidence["terminology_sha256"],
                                             evidence["assertion_profile_sha256"]),
                "Assertion profile checksum or documentation identity mismatch")
    reality_id = reality["generation"].get("run_id") or "sha256:" + digest(reality)
    require(reality_id == evidence["reality_run_id"], "Reality identity mismatch")
    source_index = {t: {r[pk]: r for r in reality[t]} for t, (pk, _) in REALITY_TABLES.items()}
    patients, encounters = source_index["patients"], source_index["encounters"]
    seen = set()
    for link in evidence["links"]:
        key = link["documentation_id"]
        require(key in idx and key not in seen and idx[key][0] == link["documentation_entity"],
                "Invalid or duplicate documentation provenance")
        seen.add(key)
        _, record = idx[key]
        patient = record["patient_id"]
        encounter = record["encounter_id"]
        require(patient in patients and (encounter is None or
                (encounter in encounters and encounters[encounter]["patient_id"] == patient)),
                "Invalid patient/encounter context")
        require(bool(link["sources"]), "Missing provenance source")
        for src in link["sources"]:
            t, id_ = src["entity"], src["id"]
            require(t in source_index and id_ in source_index[t], "Unresolved reality provenance")
            require(source_index[t][id_].get("patient_id") == patient, "Provenance patient mismatch")
    require(seen == set(idx), "Incomplete documentation provenance")
    return idx


def _persist(kind, snapshot, evidence, source_run_id, db_path, case_id=None):
    key_name = "documentation_run_id" if kind == "documentation" else "attachment_run_id"
    idx = index_records(snapshot, key_name)
    validate_references(idx)
    run = snapshot[key_name]
    snapshot_hash, evidence_hash = digest(snapshot), digest(evidence)
    with writer(_db(db_path)) as con:
        con.execute("BEGIN TRANSACTION")
        try:
            schema, ev = _create(con, kind)
            existing = con.execute(f"SELECT snapshot_sha256,evidence_sha256,source_run_id FROM {schema}.runs WHERE run_id=?",
                                   [run]).fetchone()
            if existing:
                require(existing == (snapshot_hash, evidence_hash, source_run_id),
                        "Run ID already exists with different content")
                imported = False
            else:
                con.execute(f"""INSERT INTO {schema}.runs
                    (run_id,source_run_id,snapshot_sha256,evidence_sha256,case_id,snapshot)
                    VALUES (?,?,?,?,?,?)""",
                    [run, source_run_id, snapshot_hash, evidence_hash, case_id, canonical_json(snapshot)])
                rows = [[run, table, key, row["patient_id"], row["encounter_id"], canonical_json(row)]
                        for key, (table, row) in idx.items()]
                if rows:
                    con.executemany(f"INSERT INTO {schema}.records VALUES (?,?,?,?,?,?)", rows)
                con.execute(f"INSERT INTO {ev}.manifests VALUES (?,?,?)",
                            [kind, run, canonical_json(evidence)])
                imported = True
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    return {"run_id": run, "imported": imported, "snapshot_sha256": snapshot_hash,
            "counts": {t: len(snapshot[t]) for t in snapshot_tables(snapshot)}}


def persist_documentation(baseline, evidence, db_path=None):
    # Copy via canonical serialization before validation to avoid mutable caller inputs.
    baseline, evidence = json.loads(canonical_json(baseline)), json.loads(canonical_json(evidence))
    reality = export_snapshot(evidence["reality_run_id"], _db(db_path))
    validate_baseline(baseline, evidence, reality)
    return _persist("documentation", baseline, evidence, evidence["reality_run_id"], db_path)


def persist_attachment(documentation_run_id, config, db_path=None):
    baseline, _ = export_documentation(documentation_run_id, db_path)
    variant, evidence = attach_documentation(baseline, config)
    return restore_attachment(documentation_run_id, variant, evidence, db_path)


def restore_attachment(documentation_run_id, variant, evidence, db_path=None):
    """Restore validated stored evidence without replaying a historical renderer."""
    from documentation.experiment_evidence import validate_attachment_evidence
    baseline, baseline_evidence = export_documentation(documentation_run_id, db_path)
    variant, evidence = json.loads(canonical_json(variant)), json.loads(canonical_json(evidence))
    reality = export_snapshot(baseline_evidence["reality_run_id"], _db(db_path))
    validate_attachment_evidence(baseline, variant, evidence, reality)
    return _persist("attachment", variant, evidence, documentation_run_id, db_path, evidence["configuration"]["case_id"])


def list_runs(kind, db_path=None):
    require(kind in SCHEMAS, "Unknown run type")
    db = _db(db_path)
    if not Path(db).is_file():
        return []
    with reader(db_path=db) as con:
        if not _exists(con, SCHEMAS[kind], "runs"):
            return []
        schema = _schema(con, SCHEMAS[kind])
        result = con.execute(f"""SELECT run_id, source_run_id, snapshot_sha256, case_id
            FROM {schema}.runs ORDER BY imported_at,run_id""")
        names = [d[0] for d in result.description]
        return [dict(zip(names, row)) for row in result.fetchall()]


def _export(kind, run_id, db_path):
    with reader(db_path=_db(db_path)) as con:
        schema = _schema(con, SCHEMAS[kind])
        ev = _schema(con, EVIDENCE_SCHEMA)
        row = con.execute(f"SELECT snapshot,snapshot_sha256,evidence_sha256 FROM {schema}.runs WHERE run_id=?",
                          [run_id]).fetchone()
        require(row is not None, f"Unknown {kind} run: {run_id}")
        evidence_row = con.execute(f"SELECT payload FROM {ev}.manifests WHERE kind=? AND run_id=?",
                                   [kind, run_id]).fetchone()
        require(evidence_row is not None, "Missing evaluation manifest")
        snapshot, evidence = json.loads(row[0]), json.loads(evidence_row[0])
        require(digest(snapshot) == row[1] and digest(evidence) == row[2], "Stored checksum mismatch")
        key = "documentation_run_id" if kind == "documentation" else "attachment_run_id"
        idx = index_records(snapshot, key)
        validate_references(idx)
        require(snapshot[key] == evidence[key] == run_id, "Stored run identity mismatch")
        stored = con.execute(f"SELECT documentation_id,entity,patient_id,encounter_id,payload FROM {schema}.records WHERE run_id=?",
                             [run_id]).fetchall()
        expected = {k: (t, r["patient_id"], r["encounter_id"], r) for k, (t, r) in idx.items()}
        require({k: (t, p, e, json.loads(payload)) for k,t,p,e,payload in stored} == expected,
                "Stored record projection mismatch")
        return snapshot, evidence


def export_documentation(run_id, db_path=None):
    return _export("documentation", run_id, db_path)


def export_attachment(run_id, db_path=None):
    return _export("attachment", run_id, db_path)
