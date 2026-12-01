"""Local presentation metadata, independent of immutable reality snapshots."""
from pathlib import Path

from storage_dali import qualified_schema
from utils.db import reader, writer
from workbench import available_runs


def dataset_registry(db):
    if not available_runs(db):
        return []
    with reader(db_path=str(db)) as con:
        schema = qualified_schema(con)
        has_names = con.execute("""SELECT count(*) FROM information_schema.tables
            WHERE table_catalog=current_database() AND table_schema='dali_reality'
            AND table_name='dataset_names'""").fetchone()[0]
        join = f"LEFT JOIN {schema}.dataset_names n USING (run_id)" if has_names else ""
        name = "n.display_name" if has_names else "NULL"
        result = con.execute(f"""SELECT g.run_id,g.patient_count,g.as_of,g.seed,
            g.exercise_reactions,g.imported_at,g.snapshot_sha256,
            CAST(json_extract(g.generation,'$.config.encounters_per_patient') AS INTEGER)
                AS encounters_per_patient,
            {name} AS display_name
            FROM {schema}.generation_runs g {join}
            ORDER BY g.imported_at DESC,g.run_id""")
        fields = [d[0] for d in result.description]
        return [dict(zip(fields, row)) for row in result.fetchall()]


def save_dataset_name(db, run_id, name):
    name = name.strip()
    if len(name) > 120:
        raise ValueError("Dataset name must be at most 120 characters")
    if not Path(db).is_file():
        raise ValueError("Unknown reality run")
    with writer(str(db)) as con:
        schema = qualified_schema(con)
        found = con.execute(f"SELECT count(*) FROM {schema}.generation_runs WHERE run_id=?",
                            [run_id]).fetchone()[0]
        if not found:
            raise ValueError("Unknown reality run")
        con.execute(f"""CREATE TABLE IF NOT EXISTS {schema}.dataset_names (
            run_id TEXT PRIMARY KEY, display_name TEXT NOT NULL,
            FOREIGN KEY (run_id) REFERENCES generation_runs(run_id))""")
        if name:
            con.execute(f"""INSERT INTO {schema}.dataset_names VALUES (?,?)
                ON CONFLICT (run_id) DO UPDATE SET display_name=excluded.display_name""",
                [run_id, name])
        else:
            con.execute(f"DELETE FROM {schema}.dataset_names WHERE run_id=?", [run_id])


def dataset_name(row):
    return row.get("display_name") or ("Controlled exercise" if row["exercise_reactions"]
                                        else "Configurable population")


def dataset_label(row):
    # Display a short disambiguator, not a UUID as the primary label.
    timestamp = row["imported_at"].strftime("%Y-%m-%d %H:%M")
    count = row["patient_count"]
    return f"{dataset_name(row)} · {count} patients · {timestamp} · {row['run_id'][:8]}"
