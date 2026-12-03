"""Read-only inspection helpers; no Streamlit dependency."""
import json
from datetime import datetime, timezone
from pathlib import Path

from utils.db import reader

QUERY_FILE = Path(__file__).resolve().parent / "config/utilities_queries.json"


def utc_timestamp():
    """UTC observation time; independent of canonical clinical artifacts."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def report_filename(stem, timestamp):
    """Derive a stable filename from the report's own observation time."""
    value = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Report timestamp must be timezone-aware")
    return stem + "-" + value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"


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


def terminology_catalog(db, clinical_id=None, *, version='2'):
    from documentation.terminology import Terminology
    from documentation.generators import digest
    from storage_documentation import export_documentation
    if clinical_id is None:
        from documentation.extended import CATALOG
        if version not in ('2', '3'):
            raise ValueError('Unsupported terminology catalog version')
        catalog=(Terminology(CATALOG) if version == '3' else Terminology()).catalog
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


def lineage_inventory(db):
    from dataset_registry import dataset_registry, dataset_name
    from clinical_registry import clinical_registry, clinical_name
    from experiment_registry import experiment_registry, experiment_name
    realities=dataset_registry(db)
    clinical=clinical_registry(db)
    experiments=experiment_registry(db)
    rows=[]
    for kind,items,namer in (("reality",realities,dataset_name),("clinical",clinical,clinical_name),
                             ("experiment",experiments,experiment_name)):
        for row in items:
            rows.append({"kind":kind,"run_id":row["run_id"],"name":namer(row),
                         "source_run_id":row.get("source_run_id"),"snapshot_sha256":row["snapshot_sha256"],
                         "patient_count":row.get("patient_count"),"record_count":row.get("record_count"),
                         "changed_count":row.get("changed_count"),
                         "version":row.get("generator_version") or row.get("engine_version")})
    return rows


def database_counts(db):
    """Return actual persisted run/manifest counts; absent tables count as zero."""
    from workbench import select_query
    catalog=database_catalog(db)
    objects={(r["schema"],r["name"]):r for r in catalog}
    result={}
    for label,key in (("Reality runs",("dali_reality","generation_runs")),
                      ("Clinical datasets",("dali_documentation","runs")),
                      ("Experiments",("dali_experiment","runs")),
                      ("Evidence manifests",("dali_evidence","manifests"))):
        if key not in objects:
            result[label]=0
        else:
            sql=table_query(objects[key]).replace("SELECT *","SELECT COUNT(*)",1)
            frame,_=select_query(db,sql,1)
            result[label]=int(frame.iloc[0,0])
    return result


def verify_reality_projection(db, run_id, snapshot):
    """Compare persisted typed SQL rows to the snapshot at the same run grain."""
    from collections import Counter
    from datetime import date, datetime
    from storage_dali import TABLES, columns, qualified_schema
    from documentation.attachment import require
    from documentation.generators import digest
    g=snapshot["generation"]
    def typed(value,kind):
        if value is None:
            return None
        kind=kind.rstrip("?")
        if kind=="DATE":
            return date.fromisoformat(value)
        if kind=="TIMESTAMP":
            return datetime.fromisoformat(value)
        if kind=="DOUBLE":
            return float(value)
        return value
    with reader(db_path=str(db)) as con:
        schema=qualified_schema(con)
        metadata=con.execute(f"""SELECT snapshot_sha256,persistence_schema_version,source_revision,
            source_dirty,seed,as_of,patient_count,exercise_reactions,generation
            FROM {schema}.generation_runs WHERE run_id=?""",[run_id]).fetchone()
        expected=(digest(snapshot),1,g.get("source_revision"),g.get("source_dirty"),
                  g.get("medication_allergy_seed"),datetime.fromisoformat(g["as_of"]),
                  g["count"],g["exercise_reactions"],g)
        require(metadata is not None and (*metadata[:-1],json.loads(metadata[-1]))==expected,
                "Reality generation metadata projection mismatch")
        for table in TABLES:
            fields=columns(table)
            names=",".join(quote_identifier(name) for name,_ in fields)
            actual=con.execute(f"SELECT {names} FROM {schema}.{table} WHERE run_id=?",[run_id]).fetchall()
            wanted=[tuple(typed(row[name],kind) for name,kind in fields) for row in snapshot[table]]
            require(Counter(actual)==Counter(wanted),f"Reality SQL projection mismatch: {table}")


def verify_lineage(db, kind, run_id):
    """Verify the selected dataset and its ancestors, never siblings/descendants."""
    from storage_dali import export_snapshot, validate_snapshot
    from storage_documentation import export_documentation, export_attachment
    from documentation.packages import _validate_lineage
    from documentation.experiment_evidence import validate_attachment_evidence
    from documentation.generators import digest
    from documentation.attachment import require
    rows={(r["kind"],r["run_id"]):r for r in lineage_inventory(db)}
    if kind not in ("reality","clinical","experiment") or (kind,run_id) not in rows:
        raise ValueError("Unknown selected dataset")
    chain=[]
    current=(kind,run_id)
    while current:
        require(current in rows,"Missing upstream dataset: "+str(current))
        row=rows[current]
        chain.append(row)
        parent={"experiment":"clinical","clinical":"reality","reality":None}[current[0]]
        current=(parent,row["source_run_id"]) if parent else None
    chain.reverse()
    checks=[]
    raw=baseline=doc=None
    for row in chain:
        rid=row["run_id"]
        if row["kind"]=="reality":
            raw=export_snapshot(rid,db)
            validate_snapshot(raw)
            require((raw["generation"].get("run_id") or "sha256:"+digest(raw))==rid,
                    "Reality identity mismatch")
            verify_reality_projection(db,rid,raw)
            checks.append({"check":"Reality snapshot, references and typed SQL projections","status":"verified"})
        elif row["kind"]=="clinical":
            baseline,doc=export_documentation(rid,db)
            require(doc["reality_run_id"]==row["source_run_id"],"Clinical source link mismatch")
            _validate_lineage(raw,baseline,doc)
            checks.append({"check":"Clinical snapshot, provenance, terminology and record projections","status":"verified"})
        else:
            variant,evidence=export_attachment(rid,db)
            require(evidence["documentation_run_id"]==row["source_run_id"],"Experiment source link mismatch")
            validate_attachment_evidence(baseline,variant,evidence,raw)
            checks.append({"check":"Experiment snapshot, stored mutation evidence consistency and record projections","status":"verified"})
    return {"schema_version":1,"verified_at":utc_timestamp(),"status":"verified","scope":"selected dataset and ancestors only",
            "selected":{"kind":kind,"run_id":run_id},"lineage":chain,"checks":checks,
            "limitations":"Stored integrity and audit consistency, not independent execution replay, clinical validity, authenticity or verification of derived SQL view definitions."}


def inspect_archive(data):
    """Dispatch supported ZIP types after bounded manifest discovery; never restore."""
    from io import BytesIO
    from zipfile import ZipFile
    from hashlib import sha256
    from documentation.packages import MAX_BYTES, MANIFEST, _read_json, inspect_package
    from documentation.experiment_packages import inspect_experiment_package
    if len(data)>MAX_BYTES:
        raise ValueError("Package exceeds 128 MiB compressed limit")
    with ZipFile(BytesIO(data)) as archive:
        entries=archive.infolist()
        paths=[e.filename for e in entries]
        if len(paths)!=len(set(paths)) or MANIFEST not in paths:
            raise ValueError("Missing manifest or duplicate archive paths")
        if sum(e.file_size for e in entries)>MAX_BYTES:
            raise ValueError("Package exceeds 128 MiB uncompressed limit")
        header=_read_json(archive.read(MANIFEST))
    kind=header.get("package_type")
    if kind in ("research","clinical-only"):
        manifest,*_=inspect_package(data)
    elif kind in ("experiment-research","experiment-clinical-only"):
        manifest,*_=inspect_experiment_package(data)
    else:
        raise ValueError("Unsupported package type")
    research=kind in ("research","experiment-research")
    experimental=kind=="experiment-research"
    checks=[
        {"check":"Archive structure and manifest inventory","status":"verified"},
        {"check":"Payload byte counts and SHA-256 hashes","status":"verified","files":len(manifest["files"])},
        {"check":"Recorded snapshot identity, counts and references","status":"verified"},
        {"check":"Source reality and documentation lineage","status":"verified" if research else "not applicable"},
        {"check":"CSV projections","status":"verified" if research else "not applicable"},
        {"check":"Stored mutation evidence internally consistent","status":"verified" if experimental else "not applicable"},
    ]
    return {"schema_version":1,"verified_at":utc_timestamp(),"status":"verified","package_type":kind,
            "archive_sha256":sha256(data).hexdigest(),"archive_bytes":len(data),
            "checks":checks,"manifest":manifest,
            "limitations":"Integrity against supplied evidence, not independent execution replay, authorship, authenticity or clinical validity."}


def runtime_information(db):
    """Allowlisted diagnostics; no environment dump or log collection."""
    import sys
    import subprocess
    from importlib.metadata import version, PackageNotFoundError
    from documentation import generators, attachment
    root=Path(__file__).resolve().parent
    def git(*args):
        try:
            return subprocess.check_output(["git","--no-optional-locks",*args],cwd=root,text=True,
                stderr=subprocess.DEVNULL,timeout=3).strip()
        except (OSError,subprocess.SubprocessError):
            return None
    revision=git("rev-parse","HEAD")
    status=git("status","--porcelain") if revision else None
    versions={}
    for name in ("duckdb","streamlit","pandas"):
        try:
            versions[name]=version(name)
        except PackageNotFoundError:
            versions[name]=None
    path=Path(db).expanduser().resolve()
    return {"schema_version":1,"observed_at":utc_timestamp(),"python_version":sys.version.split()[0],"python_executable":sys.executable,
            "installed_packages":versions,"repository_revision_on_disk":revision,
            "working_tree_dirty":bool(status) if status is not None else None,
            "running_documentation_generator":{"version":generators.GENERATOR_VERSION,"supported_versions":list(generators.SUPPORTED_GENERATOR_VERSIONS),"module":generators.__file__},
            "running_attachment_engine":{"version":attachment.ENGINE_VERSION,"supported_versions":list(attachment.SUPPORTED_ENGINE_VERSIONS),"module":attachment.__file__},
            "database_path":str(path),"database_bytes":path.stat().st_size if path.is_file() else None,
            "limitations":"Git revision on disk is not proof of the code loaded in memory. Local paths may be identifying; review before sharing."}
