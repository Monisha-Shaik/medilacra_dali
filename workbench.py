"""Read-side helpers for the local DALI workbench; no Streamlit dependency."""
from pathlib import Path

import duckdb
import pandas as pd

from storage_dali import TABLES, columns, qualified_schema, list_runs
from utils.db import reader


def available_runs(db_path):
    """A new database or a legacy-only database has no DALI runs."""
    if not Path(db_path).is_file():
        return []
    with reader(db_path=str(db_path)) as con:
        exists = con.execute("""SELECT count(*) FROM information_schema.tables
            WHERE table_catalog=current_database() AND table_schema='dali_reality'
              AND table_name='generation_runs'""").fetchone()[0]
    return list_runs(db_path) if exists else []


def entity_frame(db_path, run_id, table, *, patient_id=None, encounter_id=None):
    """Read one run with optional identity filters; identifiers are allowlisted."""
    if table not in TABLES and table != "exposure_history":
        raise ValueError("Unknown entity table")
    names = {name for name, _ in columns(table)} if table in TABLES else {
        "patient_id", "encounter_id"}
    filters, params = ["run_id=?"], [run_id]
    for key, value in (("patient_id", patient_id), ("encounter_id", encounter_id)):
        if value is not None:
            if key not in names:
                raise ValueError(f"{table} has no {key}")
            filters.append(f"{key}=?")
            params.append(value)
    with reader(db_path=str(db_path)) as con:
        schema = qualified_schema(con)
        order = "administered_at" if table == "exposure_history" else TABLES[table][0]
        return con.execute(f"SELECT * FROM {schema}.{table} WHERE " +
                           " AND ".join(filters) + f" ORDER BY {order}", params).fetchdf()


def run_counts(db_path, run_id):
    with reader(db_path=str(db_path)) as con:
        schema = qualified_schema(con)
        return {table: con.execute(f"SELECT count(*) FROM {schema}.{table} WHERE run_id=?",
                                  [run_id]).fetchone()[0] for table in TABLES}


def select_query(db_path, sql, limit=1000):
    """Single SELECT only, read-only local DB, bounded displayed rows.

    This is a local trusted-user tool, not a multi-tenant SQL sandbox.
    Disable external file/network access on this dedicated connection.
    """
    if not 1 <= limit <= 10000:
        raise ValueError("Result limit must be 1–10000")
    with duckdb.connect(str(db_path), read_only=True,
                        config={"enable_external_access": "false"}) as con:
        statements = con.extract_statements(sql)
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise ValueError("Enter exactly one SELECT statement (WITH queries are supported)")
        result = con.execute(sql)
        names = [d[0] for d in result.description]
        rows = result.fetchmany(limit + 1)
        return pd.DataFrame(rows[:limit], columns=names), len(rows) > limit
