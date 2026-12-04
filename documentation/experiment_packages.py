"""Portable attachment packages. Historical evidence is validated, not rerendered."""
import io
from datetime import datetime, timezone
from zipfile import ZipFile, ZIP_DEFLATED

from dataset_registry import dataset_registry, dataset_name, save_dataset_name
from clinical_registry import clinical_registry, clinical_name, save_clinical_name
from experiment_registry import experiment_registry, experiment_name, save_experiment_name
from storage_dali import export_snapshot, persist_snapshot
from storage_documentation import (export_documentation, export_attachment,
                                   persist_documentation, restore_attachment)
from .attachment import index_records, validate_references, require
from .experiment_evidence import validate_attachment_evidence
from .generators import TABLES, EXTENDED_TABLES, snapshot_tables, digest
from .packages import (MAX_BYTES, README, MANIFEST, REALITY_PATH, EVIDENCE_PATH,
                       RESEARCH_README, CLINICAL_README, json_bytes, csv_bytes, inventory,
                       _name, _read_json, _validate_lineage, _research_metadata)

ATTACHED = "clinical/attached.json"
BASELINE = "clinical/baseline.json"
CONFIG = "configuration/attachment.json"
MUTATION = "evaluation/mutation-evidence.json"


def roles_for(research, tables=TABLES):
    roles = {README:"instructions", ATTACHED:"clinical"}
    if research:
        roles.update({REALITY_PATH:"research-only-reality", BASELINE:"source-clinical",
                      CONFIG:"experimental-configuration", EVIDENCE_PATH:"evaluation-only",
                      MUTATION:"evaluation-only",
                      **{f"tables/{group}/{t}.csv":"clinical-projection"
                         for group in ("baseline","attached") for t in tables}})
    return roles


def create_experiment_package(variant, name, *, baseline=None, reality=None, documentation_evidence=None,
                              mutation_evidence=None, reality_name="", source_name=""):
    validate_references(index_records(variant,"attachment_run_id"))
    research = any(x is not None for x in (baseline,reality,documentation_evidence,mutation_evidence))
    require(not research or all(x is not None for x in (baseline,reality,documentation_evidence,mutation_evidence)),
            "Research package requires complete experimental lineage")
    payloads = {ATTACHED:json_bytes(variant),
                README:(RESEARCH_README if research else CLINICAL_README).encode("utf-8")}
    manifest = {"schema_version":1,"package_type":"experiment-research" if research else "experiment-clinical-only",
                "experiment_name":_name(name),"attachment_run_id":variant["attachment_run_id"],
                "attachment_sha256":digest(variant),"record_counts":{t:len(variant[t]) for t in snapshot_tables(variant)},
                "exported_at":datetime.now(timezone.utc).isoformat()}
    if research:
        _validate_lineage(reality,baseline,documentation_evidence)
        validate_attachment_evidence(baseline,variant,mutation_evidence,reality)
        manifest.update(_research_metadata(reality,baseline,documentation_evidence,reality_name))
        manifest.update(clinical_name=_name(source_name), documentation_run_id=baseline["documentation_run_id"],
                        documentation_sha256=digest(baseline), engine_version=mutation_evidence["engine_version"],
                        configuration_sha256=digest(mutation_evidence["configuration"]),
                        mutation_evidence_sha256=digest(mutation_evidence))
        for path,obj in ((BASELINE,baseline),(REALITY_PATH,reality),(EVIDENCE_PATH,documentation_evidence),
                         (MUTATION,mutation_evidence),(CONFIG,mutation_evidence["configuration"])):
            payloads[path]=json_bytes(obj)
        for group,snapshot in (("baseline",baseline),("attached",variant)):
            for t in snapshot_tables(snapshot):
                payloads[f"tables/{group}/{t}.csv"]=csv_bytes(t,snapshot[t],snapshot['schema_version'])
    manifest["files"]=inventory(payloads,roles_for(research, snapshot_tables(variant)))
    payloads[MANIFEST]=json_bytes(manifest)
    require(sum(map(len,payloads.values()))<=MAX_BYTES,"Package exceeds 128 MiB uncompressed limit")
    out=io.BytesIO()
    with ZipFile(out,"w",compression=ZIP_DEFLATED) as archive:
        for path,data in sorted(payloads.items()):
            archive.writestr(path,data)
    require(out.tell()<=MAX_BYTES,"Package exceeds 128 MiB compressed limit")
    return out.getvalue()


def inspect_experiment_package(data):
    require(len(data)<=MAX_BYTES,"Package exceeds 128 MiB compressed limit")
    with ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        paths=[e.filename for e in entries]
        require(len(paths)==len(set(paths)) and MANIFEST in paths and
                set(paths)<=set(roles_for(True, EXTENDED_TABLES))|{MANIFEST},"Unexpected or duplicate package paths")
        require(sum(e.file_size for e in entries)<=MAX_BYTES,"Package exceeds 128 MiB uncompressed limit")
        manifest=_read_json(archive.read(MANIFEST))
        require(manifest["schema_version"]==1 and manifest["package_type"] in
                ("experiment-research","experiment-clinical-only"),"Unsupported experiment package")
        research=manifest["package_type"]=="experiment-research"
        table_names = manifest["record_counts"]
        require(set(table_names) in (set(TABLES), set(EXTENDED_TABLES)), "Unsupported record inventory")
        tables = EXTENDED_TABLES if "recorded_conditions" in table_names else TABLES
        roles=roles_for(research, tables)
        require(set(paths)==set(roles)|{MANIFEST},"Package file set mismatch")
        payloads={p:archive.read(p) for p in roles}
        require(manifest["files"]==inventory(payloads,roles),"Package file inventory or checksum mismatch")
    variant=_read_json(payloads[ATTACHED])
    validate_references(index_records(variant,"attachment_run_id"))
    _name(manifest["experiment_name"])
    datetime.fromisoformat(manifest["exported_at"])
    require(manifest["attachment_run_id"]==variant["attachment_run_id"] and
            manifest["attachment_sha256"]==digest(variant) and
            manifest["record_counts"]=={t:len(variant[t]) for t in snapshot_tables(variant)},
            "Attachment manifest identity, checksum or count mismatch")
    common={"schema_version","package_type","experiment_name","attachment_run_id","attachment_sha256",
            "record_counts","exported_at","files"}
    require(payloads[README]==(RESEARCH_README if research else CLINICAL_README).encode("utf-8"),
            "Unexpected package instructions")
    if not research:
        require(set(manifest)==common,"Unexpected clinical-only metadata")
        return manifest,variant,None,None,None,None
    baseline,reality,doc,mutation=(_read_json(payloads[p]) for p in (BASELINE,REALITY_PATH,EVIDENCE_PATH,MUTATION))
    _validate_lineage(reality,baseline,doc)
    validate_attachment_evidence(baseline,variant,mutation,reality)
    require(_read_json(payloads[CONFIG])==mutation["configuration"],"Configuration mismatch")
    expected=_research_metadata(reality,baseline,doc,manifest["reality_name"])
    expected.update(clinical_name=_name(manifest["clinical_name"]),documentation_run_id=baseline["documentation_run_id"],
                    documentation_sha256=digest(baseline),engine_version=mutation["engine_version"],
                    configuration_sha256=digest(mutation["configuration"]),mutation_evidence_sha256=digest(mutation))
    require(set(manifest)==common|set(expected) and all(manifest[k]==v for k,v in expected.items()),
            "Experiment manifest lineage mismatch")
    for group,snapshot in (("baseline",baseline),("attached",variant)):
        for t in snapshot_tables(snapshot):
            require(payloads[f"tables/{group}/{t}.csv"]==csv_bytes(t,snapshot[t],snapshot['schema_version']),"CSV projection mismatch")
    return manifest,variant,baseline,reality,doc,mutation


def export_experiment_package(db, run, *, clinical_only=False):
    variant, mutation=export_attachment(run,db)
    row=next(r for r in experiment_registry(db) if r["run_id"]==run)
    if clinical_only:
        return create_experiment_package(variant,experiment_name(row))
    source=mutation["documentation_run_id"]
    baseline,doc=export_documentation(source,db)
    rid=doc["reality_run_id"]
    return create_experiment_package(variant,experiment_name(row),baseline=baseline,
        reality=export_snapshot(rid,db),documentation_evidence=doc,mutation_evidence=mutation,
        reality_name=dataset_name(next(r for r in dataset_registry(db) if r["run_id"]==rid)),
        source_name=clinical_name(next(r for r in clinical_registry(db) if r["run_id"]==source)))


def import_experiment_package(db,data):
    from .packages import require_import_type
    require_import_type(data, 'experiment-research')
    m,variant,baseline,reality,doc,mutation=inspect_experiment_package(data)
    require(reality is not None,"Clinical-only packages cannot restore experimental lineage")
    rid,did,aid=m["reality_run_id"],m["documentation_run_id"],m["attachment_run_id"]
    raw_rows={r["run_id"]:r for r in dataset_registry(db)}
    doc_rows={r["run_id"]:r for r in clinical_registry(db)}
    exp_rows={r["run_id"]:r for r in experiment_registry(db)}
    if rid in raw_rows:
        require(export_snapshot(rid,db)==reality,"Existing reality conflicts with package")
    if did in doc_rows:
        require(export_documentation(did,db)==(baseline,doc),"Existing documentation conflicts with package")
    if aid in exp_rows:
        require(export_attachment(aid,db)==(variant,mutation),"Existing experiment conflicts with package")
    raw_result=persist_snapshot(reality,db)
    doc_result=persist_documentation(baseline,doc,db)
    exp_result=restore_attachment(did,variant,mutation,db)
    for rows,run,name,save in ((raw_rows,rid,m["reality_name"],save_dataset_name),
                               (doc_rows,did,m["clinical_name"],save_clinical_name),
                               (exp_rows,aid,m["experiment_name"],save_experiment_name)):
        if not rows.get(run,{}).get("display_name"):
            save(db,run,name)
    return {"reality_run_id":rid,"documentation_run_id":did,"attachment_run_id":aid,
            "reality_imported":raw_result["imported"],"documentation_imported":doc_result["imported"],
            "attachment_imported":exp_result["imported"]}
