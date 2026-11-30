"""Atomic, run-scoped persistence of DALI raw reality snapshots.

The inherited main-schema tables remain available for older MediLacra callers.
DALI preserves the entire approved patient/encounter grain in its own schema.
"""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from utils.db import writer, reader


# Ordered dependency-first schemas. A '?' marks a nullable field.
TABLES = {
    "medications": ("medication_id", """medication_id TEXT, ingredient_id TEXT, ingredient_name TEXT,
        drug_class TEXT, strength DOUBLE, strength_unit TEXT, dose_form TEXT, route TEXT"""),
    "allergens": ("allergen_id", """allergen_id TEXT, ingredient_id TEXT, substance TEXT"""),
    "reactions": ("reaction_id", """reaction_id TEXT, name TEXT, body_system TEXT, synthetic_use TEXT"""),
    "patients": ("patient_id", """patient_id TEXT, patient_name TEXT, date_of_birth DATE, sex TEXT,
        gender TEXT, race TEXT, ethnicity TEXT, marital_status TEXT, language TEXT, employer TEXT,
        ssn TEXT, address TEXT, phone TEXT, email TEXT, zip_code TEXT, city TEXT, state TEXT"""),
    "encounters": ("encounter_id", """encounter_id TEXT, patient_id TEXT, visit_number TEXT,
        account_number TEXT, patient_class TEXT, assigned_patient_location TEXT,
        admit_datetime TIMESTAMP, discharge_datetime TIMESTAMP, hospital_service TEXT,
        admit_source TEXT, discharge_disposition TEXT, ordering_provider_id TEXT,
        ordering_provider_name TEXT, attending_provider_id TEXT, attending_provider_name TEXT,
        attending_provider_taxonomy TEXT, attending_provider_specialty TEXT,
        mid_level_provider_id TEXT, mid_level_provider_name TEXT, referring_provider_id TEXT,
        referring_provider_name TEXT, placer_order_number TEXT, filler_order_number TEXT,
        place_of_service_code TEXT, place_of_service_description TEXT"""),
    "patient_allergies": ("allergy_id", """allergy_id TEXT, patient_id TEXT, allergen_id TEXT,
        onset_at TIMESTAMP, resolved_at TIMESTAMP?"""),
    "medication_orders": ("order_id", """order_id TEXT, patient_id TEXT, encounter_id TEXT,
        medication_id TEXT, ordering_provider_id TEXT, ordered_at TIMESTAMP, dose DOUBLE,
        dose_unit TEXT, route TEXT, status TEXT"""),
    "medication_administrations": ("administration_id", """administration_id TEXT, patient_id TEXT,
        encounter_id TEXT, order_id TEXT?, medication_id TEXT, administered_at TIMESTAMP,
        dose DOUBLE, dose_unit TEXT, route TEXT, administering_provider_id TEXT?,
        administration_actor_type TEXT"""),
    "allergic_reactions": ("reaction_event_id", """reaction_event_id TEXT, allergy_id TEXT,
        patient_id TEXT, encounter_id TEXT?, administration_id TEXT, reaction_id TEXT,
        onset_at TIMESTAMP, resolved_at TIMESTAMP?, severity TEXT"""),
    "medication_outcomes": ("outcome_id", """outcome_id TEXT, patient_id TEXT, administration_id TEXT,
        observation_start_at TIMESTAMP, observation_end_at TIMESTAMP, outcome_type TEXT,
        allergic_reaction_event_id TEXT?, nonallergic_reaction_id TEXT?,
        nonallergic_onset_at TIMESTAMP?, nonallergic_resolved_at TIMESTAMP?,
        nonallergic_severity TEXT?"""),
}

# All references are scoped to the SAME run; no global clinical IDs.
REFERENCES = {
    "encounters": {"patient_id": "patients"},
    "patient_allergies": {"patient_id": "patients", "allergen_id": "allergens"},
    "medication_orders": {"patient_id": "patients", "encounter_id": "encounters", "medication_id": "medications"},
    "medication_administrations": {"patient_id": "patients", "encounter_id": "encounters",
                                   "order_id": "medication_orders", "medication_id": "medications"},
    "allergic_reactions": {"patient_id": "patients", "encounter_id": "encounters",
                          "allergy_id": "patient_allergies", "administration_id": "medication_administrations",
                          "reaction_id": "reactions"},
    "medication_outcomes": {"patient_id": "patients", "administration_id": "medication_administrations",
                            "allergic_reaction_event_id": "allergic_reactions", "nonallergic_reaction_id": "reactions"},
}
UNIQUE = {
    "encounters": ["patient_id, visit_number"],
    "patient_allergies": ["patient_id, allergen_id"],
    "medication_administrations": ["order_id"],
    "allergic_reactions": ["administration_id"],
    "medication_outcomes": ["administration_id"],
}


def columns(table):
    return [tuple(c.strip().split()) for c in TABLES[table][1].split(",")]


def canonical_json(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


REALITY_SCHEMA = "dali_reality"


def qualified_schema(con):
    """Resolve the connected catalog and reserve a distinct reality schema name."""
    catalog = con.execute("SELECT current_database()").fetchone()[0]
    if catalog.lower() == REALITY_SCHEMA:
        raise ValueError("Database catalog must not be named dali_reality; use dali.duckdb")
    return '"' + catalog.replace('"', '""') + '".' + REALITY_SCHEMA


def _schema(con):
    schema = qualified_schema(con)
    # A prior development build could have successfully imported into a
    # differently named database. Do not silently hide its persisted runs.
    legacy = con.execute("""
        SELECT count(*) FROM information_schema.tables
        WHERE table_catalog = current_database()
          AND table_schema = 'dali' AND table_name = 'generation_runs'
    """).fetchone()[0]
    if legacy:
        raise ValueError("Legacy DALI persistence schema detected; export its snapshots before migration")
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    con.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.generation_runs (
        run_id TEXT PRIMARY KEY, snapshot_sha256 TEXT NOT NULL UNIQUE,
        persistence_schema_version INTEGER NOT NULL,
        imported_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
        source_revision TEXT, source_dirty BOOLEAN, seed BIGINT,
        as_of TIMESTAMP NOT NULL, patient_count INTEGER NOT NULL,
        exercise_reactions BOOLEAN NOT NULL, generation JSON NOT NULL,
        raw_snapshot JSON NOT NULL
    )""")
    for table, (pk, _) in TABLES.items():
        specs = ["run_id TEXT NOT NULL"]
        specs += [f"{name} {kind.rstrip('?')}" + ("" if kind.endswith("?") else " NOT NULL")
                  for name, kind in columns(table)]
        specs += [f"PRIMARY KEY (run_id, {pk})",
                  "FOREIGN KEY (run_id) REFERENCES generation_runs(run_id)"]
        specs += [f"FOREIGN KEY (run_id, {field}) REFERENCES {target}(run_id, {TABLES[target][0]})"
                  for field, target in REFERENCES.get(table, {}).items()]
        specs += [f"UNIQUE (run_id, {key})" for key in UNIQUE.get(table, [])]
        con.execute(f"CREATE TABLE IF NOT EXISTS {schema}.{table} (" + ", ".join(specs) + ")")
    con.execute(f"""CREATE OR REPLACE VIEW {schema}.exposure_history AS
        SELECT a.run_id, a.patient_id, a.encounter_id, a.order_id, a.administration_id,
               m.ingredient_name, a.medication_id, a.administered_at, a.dose, a.dose_unit,
               a.administration_actor_type, o.outcome_id, o.outcome_type,
               o.observation_start_at, o.observation_end_at,
               COALESCE(rr.name, nr.name) AS reaction_name,
               COALESCE(r.onset_at, o.nonallergic_onset_at) AS reaction_onset_at,
               COALESCE(r.resolved_at, o.nonallergic_resolved_at) AS reaction_resolved_at,
               COALESCE(r.severity, o.nonallergic_severity) AS reaction_severity,
               r.allergy_id
        FROM {REALITY_SCHEMA}.medication_administrations a
        JOIN {REALITY_SCHEMA}.medications m USING (run_id, medication_id)
        JOIN {REALITY_SCHEMA}.medication_outcomes o USING (run_id, administration_id)
        LEFT JOIN {REALITY_SCHEMA}.allergic_reactions r ON r.run_id=o.run_id
            AND r.reaction_event_id=o.allergic_reaction_event_id
        LEFT JOIN {REALITY_SCHEMA}.reactions rr ON rr.run_id=r.run_id AND rr.reaction_id=r.reaction_id
        LEFT JOIN {REALITY_SCHEMA}.reactions nr ON nr.run_id=o.run_id AND nr.reaction_id=o.nonallergic_reaction_id
    """)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _dt(value):
    result = datetime.fromisoformat(value)
    _require(result.tzinfo is None, "Expected timezone-naive clinical timestamp")
    return result


def _active(a, when):
    return _dt(a["onset_at"]) <= when and (
        a["resolved_at"] is None or when < _dt(a["resolved_at"]))


def validate_snapshot(data):
    """Validate the current longitudinal JSON contract before writing anything."""
    _require(isinstance(data, dict) and set(data) == set(TABLES) | {"generation"},
             "Expected current longitudinal reality snapshot")
    generation = data["generation"]
    _require(isinstance(generation, dict) and isinstance(generation.get("config"), dict)
             and generation["config"].get("schema_version") == 1,
             "Expected longitudinal generation configuration v1")
    cfg = generation["config"]
    cutoff = _dt(generation["as_of"])
    _require(type(generation["count"]) is int and generation["count"] > 0
             and generation["count"] == len(data["patients"]), "Patient count mismatch")
    _require(type(generation["exercise_reactions"]) is bool, "Invalid exercise flag")
    idx = {}
    for table, (pk, _) in TABLES.items():
        rows = data[table]
        _require(isinstance(rows, list), f"{table} must be a list")
        expected = {name for name, _ in columns(table)}
        by_id = {}
        for row in rows:
            _require(isinstance(row, dict) and set(row) == expected, f"Unexpected fields in {table}")
            for name, kind in columns(table):
                v = row[name]
                if v is None:
                    _require(kind.endswith("?"), f"Required field is null: {table}.{name}")
                elif kind.rstrip("?") == "DOUBLE":
                    _require(type(v) in (int, float), f"Expected number: {table}.{name}")
                else:
                    _require(isinstance(v, str), f"Expected string: {table}.{name}")
                    if kind.rstrip("?") in ("TIMESTAMP", "DATE"):
                        _dt(v)
            key = row[pk]
            _require(bool(key) and key not in by_id, f"Duplicate or empty {table} ID: {key}")
            by_id[key] = row
        idx[table] = by_id
    for table, fields in REFERENCES.items():
        for row in data[table]:
            for field, target in fields.items():
                key = row[field]
                if key is not None:
                    _require(key in idx[target], f"Unresolved {table}.{field}: {key}")
    patients, encounters = idx["patients"], idx["encounters"]
    meds, allergens = idx["medications"], idx["allergens"]
    _require({a["ingredient_id"] for a in allergens.values()} <=
             {m["ingredient_id"] for m in meds.values()}, "Unresolved allergen ingredient")
    by_patient = {}
    for e in encounters.values():
        start, end = _dt(e["admit_datetime"]), _dt(e["discharge_datetime"])
        _require(_dt(patients[e["patient_id"]]["date_of_birth"]) <= start < end <= cutoff,
                 "Invalid encounter period")
        by_patient.setdefault(e["patient_id"], []).append((start, end))
    for patient_id in patients:
        periods = sorted(by_patient.get(patient_id, []))
        _require(len(periods) == cfg["encounters_per_patient"], "Encounter count mismatch")
        _require(all(a[1] < b[0] for a, b in zip(periods, periods[1:])), "Overlapping encounters")
    for a in data["patient_allergies"]:
        onset = _dt(a["onset_at"])
        _require(_dt(patients[a["patient_id"]]["date_of_birth"]) <= onset <= cutoff, "Invalid allergy onset")
        _require(a["resolved_at"] is None or onset < _dt(a["resolved_at"]) <= cutoff, "Invalid allergy resolution")
    for o in data["medication_orders"]:
        e = encounters[o["encounter_id"]]
        _require(o["patient_id"] == e["patient_id"] and o["ordering_provider_id"] == e["ordering_provider_id"],
                 "Order patient or provider mismatch")
        _require(_dt(e["admit_datetime"]) <= _dt(o["ordered_at"]) <= _dt(e["discharge_datetime"]),
                 "Order outside encounter")
        _require(o["status"] in ("active", "completed", "cancelled") and o["dose"] > 0, "Invalid order")
    orders = idx["medication_orders"]
    admins = idx["medication_administrations"]
    administered = Counter()
    for a in admins.values():
        e = encounters[a["encounter_id"]]
        when = _dt(a["administered_at"])
        _require(a["patient_id"] == e["patient_id"] and
                 _dt(e["admit_datetime"]) <= when <= _dt(e["discharge_datetime"]),
                 "Administration patient or time mismatch")
        _require(a["dose"] > 0, "Invalid administration dose")
        actor = a["administration_actor_type"]
        _require((actor == "patient" and a["administering_provider_id"] is None)
                 or (actor == "provider" and a["administering_provider_id"] == e["attending_provider_id"]),
                 "Invalid administration actor")
        if a["order_id"] is not None:
            o = orders[a["order_id"]]
            _require(all(a[k] == o[k] for k in ("patient_id", "encounter_id", "medication_id", "dose", "dose_unit", "route"))
                     and _dt(o["ordered_at"]) < when, "Administration/order mismatch")
            administered[o["order_id"]] += 1
    for oid, o in orders.items():
        _require(administered[oid] == int(o["status"] == "completed"), "Order completion mismatch")
    reactions = idx["allergic_reactions"]
    for r in reactions.values():
        a = admins[r["administration_id"]]
        allergy = idx["patient_allergies"][r["allergy_id"]]
        e = encounters[a["encounter_id"]]
        exposure, onset = _dt(a["administered_at"]), _dt(r["onset_at"])
        _require(r["patient_id"] == a["patient_id"] == allergy["patient_id"]
                 and meds[a["medication_id"]]["ingredient_id"] == allergens[allergy["allergen_id"]]["ingredient_id"]
                 and _active(allergy, exposure), "Reaction susceptibility mismatch")
        _require(exposure < onset <= cutoff and
                 (r["resolved_at"] is None or onset < _dt(r["resolved_at"]) <= cutoff),
                 "Invalid allergic reaction period")
        expected_enc = a["encounter_id"] if _dt(e["admit_datetime"]) <= onset <= _dt(e["discharge_datetime"]) else None
        _require(r["encounter_id"] == expected_enc, "Reaction encounter mismatch")
        _require(idx["reactions"][r["reaction_id"]]["synthetic_use"] == "allergic",
                 "Allergic manifestation mismatch")
    seen, linked = set(), set()
    for o in data["medication_outcomes"]:
        aid = o["administration_id"]
        a = admins[aid]
        start, end = _dt(o["observation_start_at"]), _dt(o["observation_end_at"])
        _require(aid not in seen and o["patient_id"] == a["patient_id"], "Duplicate or mismatched outcome")
        seen.add(aid)
        _require(start == _dt(a["administered_at"]) and start < end <= cutoff
                 and (end-start).total_seconds() == cfg["observation_hours"] * 3600,
                 "Invalid observation window")
        non = [o[k] for k in ("nonallergic_reaction_id", "nonallergic_onset_at",
                             "nonallergic_resolved_at", "nonallergic_severity")]
        rid = o["allergic_reaction_event_id"]
        kind = o["outcome_type"]
        if kind == "allergic_reaction":
            _require(rid is not None and rid not in linked and all(x is None for x in non),
                     "Invalid allergic outcome")
            r = reactions[rid]
            _require(r["administration_id"] == aid and start < _dt(r["onset_at"]) <= end,
                     "Allergic outcome event mismatch")
            linked.add(rid)
        elif kind == "nonallergic_reaction":
            _require(rid is None and all(x is not None for x in non), "Invalid nonallergic outcome")
            _require(idx["reactions"][non[0]]["synthetic_use"] == "nonallergic" and
                     start < _dt(non[1]) <= end and _dt(non[1]) < _dt(non[2]) <= cutoff,
                     "Invalid nonallergic reaction")
        elif kind == "no_reaction":
            _require(rid is None and all(x is None for x in non), "Invalid no-reaction outcome")
        else:
            raise ValueError(f"Unknown outcome type: {kind}")
    _require(seen == set(admins) and linked == set(reactions), "Incomplete exposure outcomes")
    return {table: len(data[table]) for table in TABLES}


def persist_snapshot(data, db_path=None):
    """Append one complete snapshot atomically; repeat import is a no-op."""
    payload = canonical_json(data)
    # Validate the exact immutable representation that will be stored.
    data = json.loads(payload)
    counts = validate_snapshot(data)
    digest = sha256(payload.encode("utf-8")).hexdigest()
    g = data["generation"]
    # Earlier longitudinal files have no generation UUID; derive stable identity from content.
    run_id = g.get("run_id") or "sha256:" + digest
    _require(isinstance(run_id, str) and bool(run_id), "Invalid generation run ID")
    with writer(str(db_path) if db_path is not None else None) as con:
        con.execute("BEGIN TRANSACTION")
        try:
            _schema(con)
            schema = qualified_schema(con)
            existing = con.execute(
                f"SELECT snapshot_sha256 FROM {schema}.generation_runs WHERE run_id=?", [run_id]).fetchone()
            if existing is not None:
                _require(existing[0] == digest, "Run ID already exists with different snapshot")
                imported = False
            else:
                con.execute(f"""INSERT INTO {schema}.generation_runs
                    (run_id,snapshot_sha256,persistence_schema_version,source_revision,source_dirty,
                     seed,as_of,patient_count,exercise_reactions,generation,raw_snapshot)
                    VALUES (?,?,1,?,?,?,?,?,?,?,?)""",
                    [run_id, digest, g.get("source_revision"), g.get("source_dirty"),
                     g.get("medication_allergy_seed"), g["as_of"], g["count"], g["exercise_reactions"],
                     canonical_json(g), payload])
                for table in TABLES:
                    names = [name for name, _ in columns(table)]
                    rows = [[run_id] + [r[name] for name in names] for r in data[table]]
                    if rows:
                        placeholders = ",".join("?" for _ in range(len(names)+1))
                        con.executemany(f"INSERT INTO {schema}.{table} (run_id,{','.join(names)}) VALUES ({placeholders})", rows)
                imported = True
        except Exception:
            con.execute("ROLLBACK")
            raise
        # Existing writer context commits once and closes on normal exit.
    return {"run_id": run_id, "snapshot_sha256": digest, "imported": imported, "counts": counts}


def export_snapshot(run_id, db_path=None):
    with reader(db_path=str(db_path) if db_path is not None else None) as con:
        schema = qualified_schema(con)
        row = con.execute(f"SELECT raw_snapshot, snapshot_sha256 FROM {schema}.generation_runs WHERE run_id=?",
                          [run_id]).fetchone()
    if row is None:
        raise KeyError(run_id)
    data = json.loads(row[0])
    if sha256(canonical_json(data).encode("utf-8")).hexdigest() != row[1]:
        raise ValueError("Stored snapshot checksum mismatch")
    return data


def list_runs(db_path=None):
    with reader(db_path=str(db_path) if db_path is not None else None) as con:
        schema = qualified_schema(con)
        result = con.execute(f"""SELECT run_id,snapshot_sha256,source_revision,seed,as_of,patient_count,
            exercise_reactions FROM {schema}.generation_runs ORDER BY imported_at,run_id""")
        names = [d[0] for d in result.description]
        return [dict(zip(names, row)) for row in result.fetchall()]
