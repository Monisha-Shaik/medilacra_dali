"""Presentation metadata for immutable attachment runs."""
from storage_documentation import list_runs, _schema, _exists
from utils.db import reader, writer

SCHEMA = "dali_experiment"


def experiment_registry(db, clinical_id=None):
    if not list_runs("attachment", db):
        return []
    with reader(db_path=str(db)) as con:
        schema = _schema(con, SCHEMA)
        named = _exists(con, SCHEMA, "dataset_names")
        join = f"LEFT JOIN {schema}.dataset_names n USING (run_id)" if named else ""
        name = "n.display_name" if named else "NULL"
        ev = _schema(con, "dali_evidence")
        result = con.execute(f"""SELECT g.run_id,g.source_run_id,g.snapshot_sha256,
            g.evidence_sha256,g.case_id,g.imported_at,{name} AS display_name,
            json_extract_string(e.payload,'$.engine_version') AS engine_version,
            json_array_length(json_extract(e.payload,'$.changes')) AS changed_count,
            (SELECT count(*) FROM {schema}.records r WHERE r.run_id=g.run_id) AS record_count
            FROM {schema}.runs g {join}
            LEFT JOIN {ev}.manifests e ON e.kind='attachment' AND e.run_id=g.run_id
            ORDER BY g.imported_at DESC,g.run_id""")
        columns = [d[0] for d in result.description]
        return [dict(zip(columns, row)) for row in result.fetchall()
                if clinical_id is None or row[1] == clinical_id]


def save_experiment_name(db, run_id, name):
    name = name.strip()
    if len(name) > 120:
        raise ValueError("Experiment name must be at most 120 characters")
    if run_id not in {r["run_id"] for r in experiment_registry(db)}:
        raise ValueError("Unknown experiment")
    with writer(str(db)) as con:
        schema = _schema(con, SCHEMA)
        con.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.dataset_names (
            run_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
            FOREIGN KEY (run_id) REFERENCES runs(run_id))""")
        if name:
            con.execute(f"""INSERT INTO {schema}.dataset_names VALUES (?,?)
                ON CONFLICT (run_id) DO UPDATE SET display_name=excluded.display_name""", [run_id, name])
        else:
            con.execute(f"DELETE FROM {schema}.dataset_names WHERE run_id=?", [run_id])


def experiment_name(row):
    return row.get("display_name") or (row.get("case_id") or "Experiment").replace("-", " ").capitalize()


def experiment_label(row):
    return (f"{experiment_name(row)} · {row['record_count']} records · "
            f"{row['changed_count']} changes · v{row['engine_version']} · {row['run_id'][:8]}")
