"""Read-only inspection helpers; no Streamlit dependency."""
import json
from pathlib import Path

from utils.db import reader

QUERY_FILE = Path(__file__).resolve().parent / "config/utilities_queries.json"


def quote_identifier(value):
    return '"' + value.replace('"', '""') + '"'


def database_catalog(db):
    """Discover current database tables/views and their columns, including legacy schemas."""
    if not Path(db).is_file():
        return []
    with reader(db_path=str(db), config={"enable_external_access": "false"}) as con:
        rows = con.execute("""SELECT t.table_catalog,t.table_schema,t.table_name,t.table_type,
            c.column_name,c.data_type,c.is_nullable
            FROM information_schema.tables t
            LEFT JOIN information_schema.columns c USING (table_catalog,table_schema,table_name)
            WHERE t.table_catalog=current_database()
            ORDER BY t.table_schema,t.table_name,c.ordinal_position""").fetchall()
    objects = {}
    for catalog,schema,name,kind,column,dtype,nullable in rows:
        entry = objects.setdefault((catalog,schema,name), {
            "catalog":catalog,"schema":schema,"name":name,"type":kind,"columns":[]})
        if column is not None:
            entry["columns"].append({"name":column,"type":dtype,"nullable":nullable})
    return list(objects.values())


def table_query(entry):
    qualified = ".".join(quote_identifier(entry[k]) for k in ("catalog","schema","name"))
    return "SELECT * FROM " + qualified + ";"


def example_queries(catalog, active):
    """Return available examples and explicit reasons for disabled ones."""
    config=json.loads(QUERY_FILE.read_text(encoding="utf-8"))
    if config["schema_version"] != 1:
        raise ValueError("Unsupported example query schema")
    tables={r["schema"]+"."+r["name"] for r in catalog}
    results=[]
    for query in config["queries"]:
        row=dict(query)
        missing=sorted(set(row["requires"])-tables)
        scope=row.get("scope")
        reason="Missing tables: "+", ".join(missing) if missing else None
        if not reason and scope and not active.get(scope):
            reason="No active "+scope+" dataset"
        row["unavailable"]=reason
        if not reason and scope:
            value=active[scope].replace("'","''")
            row["sql"]=row["sql"].replace("{{run_id}}","'"+value+"'")
        results.append(row)
    return results
