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


def reference_entities(db, reality_id=None):
    """Historical reference definitions come from the immutable source snapshot."""
    from hl7_demo.medication_reference import load_medications, load_allergens, load_reactions
    from storage_dali import export_snapshot
    from documentation.generators import digest
    loaders={"medications":load_medications,"allergens":load_allergens,"reactions":load_reactions}
    if reality_id is None:
        entities={name:list(loader().values()) for name,loader in loaders.items()}
    else:
        raw=export_snapshot(reality_id,db)
        entities={name:raw[name] for name in loaders}
    return {"source":"stored reality" if reality_id else "current local files",
            "reality_run_id":reality_id,"catalog_sha256":digest(entities),"entities":entities}


def terminology_catalog(db, clinical_id=None):
    from documentation.terminology import Terminology
    from documentation.generators import digest
    from storage_documentation import export_documentation
    if clinical_id is None:
        catalog=Terminology().catalog
    else:
        _,evidence=export_documentation(clinical_id,db)
        catalog=evidence["terminology_catalog"]
        if digest(catalog)!=evidence["terminology_sha256"]:
            raise ValueError("Stored terminology checksum mismatch")
    return {"source":"stored clinical evidence" if clinical_id else "current local files",
            "documentation_run_id":clinical_id,"catalog_sha256":digest(catalog),"catalog":catalog}


def filter_terminology(entries, system=None, role=None, search=""):
    term=search.strip().casefold()
    return [row for row in entries if (not system or row["system"]==system)
            and (not role or row["role"]==role)
            and (not term or any(term in str(v).casefold() for v in row.values()))]
