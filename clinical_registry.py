"""Clinical dataset presentation metadata; no changes to immutable runs."""
from storage_documentation import list_runs, _schema, _exists
from utils.db import reader, writer

SCHEMA = "dali_documentation"


def clinical_registry(db, reality_id=None):
    if not list_runs("documentation", db):
        return []
    with reader(db_path=str(db)) as con:
        schema = _schema(con, SCHEMA)
        named = _exists(con, SCHEMA, "dataset_names")
        join = f"LEFT JOIN {schema}.dataset_names n USING (run_id)" if named else ""
        name = "n.display_name" if named else "NULL"
        evidence = _schema(con, "dali_evidence")
        rows = con.execute(f"""SELECT g.run_id,g.source_run_id,g.snapshot_sha256,
            g.imported_at,{name} AS display_name,
            json_extract_string(e.payload, '$.generator_version') AS generator_version,
            (SELECT count(*) FROM {schema}.records r WHERE r.run_id=g.run_id) AS record_count
            FROM {schema}.runs g {join}
            LEFT JOIN {evidence}.manifests e ON e.kind='documentation' AND e.run_id=g.run_id
            ORDER BY g.imported_at DESC,g.run_id""")
        fields = [d[0] for d in rows.description]
        return [dict(zip(fields, row)) for row in rows.fetchall()
                if reality_id is None or row[1] == reality_id]


def save_clinical_name(db, run_id, name):
    name = name.strip()
    if len(name) > 120:
        raise ValueError("Clinical dataset name must be at most 120 characters")
    with writer(str(db)) as con:
        schema = _schema(con, SCHEMA)
        if not _exists(con, SCHEMA, "runs") or not con.execute(
                f"SELECT count(*) FROM {schema}.runs WHERE run_id=?", [run_id]).fetchone()[0]:
            raise ValueError("Unknown clinical dataset")
        con.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.dataset_names (
            run_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
            FOREIGN KEY (run_id) REFERENCES runs(run_id))""")
        if name:
            con.execute(f"""INSERT INTO {schema}.dataset_names VALUES (?,?)
                ON CONFLICT (run_id) DO UPDATE SET display_name=excluded.display_name""", [run_id, name])
        else:
            con.execute(f"DELETE FROM {schema}.dataset_names WHERE run_id=?", [run_id])


def clinical_name(row):
    return row.get("display_name") or "Complete baseline"


def clinical_label(row):
    return (f"{clinical_name(row)} · v{row['generator_version'] or 'unknown'} · {row['record_count']} records · "
            f"{row['imported_at']:%Y-%m-%d %H:%M} · {row['run_id'][:8]}")
