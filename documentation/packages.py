"""Portable, checked research packages. JSON is authoritative; CSV is a projection."""
import csv
import io
import json
from datetime import datetime, timezone
from dataclasses import fields
from hashlib import sha256
from zipfile import ZipFile, ZIP_DEFLATED
from uuid import uuid5, NAMESPACE_URL

from dataset_registry import dataset_registry, dataset_name, save_dataset_name
from clinical_registry import clinical_registry, clinical_name, save_clinical_name
from storage_dali import canonical_json, validate_snapshot, persist_snapshot, export_snapshot
from storage_documentation import validate_baseline, persist_documentation, export_documentation
from .attachment import models_for, index_records, validate_references, require
from .generators import TABLES, EXTENDED_TABLES, snapshot_tables, digest

MAX_BYTES = 128 * 1024 * 1024
CLINICAL_PATH = "clinical/documentation.json"
REALITY_PATH = "reality/reality.json"
EVIDENCE_PATH = "evaluation/documentation-evidence.json"
README = "README.md"
MANIFEST = "manifest.json"
RESEARCH_README = """# DALI research package
Synthetic data only. Not clinical advice or a clinical validation result.
Clinical JSON is the authoritative recorded representation. CSV tables are
analytical projections; nested values are JSON cells and null/omitted fields may
both appear blank. Reality and evaluation files are research-only truth and
lineage. Do not supply them to a clinical assessment application. The manifest
checks byte integrity, not authorship, clinical truth, or authenticity.
"""
CLINICAL_README = """# DALI clinical-only package
Synthetic clinical documentation only. No raw reality or evaluation evidence.
Clinical JSON is authoritative. This package is not a clinical validation result
and cannot restore a full research dataset. Manifest hashes check byte integrity,
not authorship or clinical truth.
"""


def json_bytes(value):
    return (canonical_json(value) + "\n").encode("utf-8")


def csv_bytes(table, rows, schema=1):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=[f.name for f in fields(models_for(schema)[table])],
                            lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: canonical_json(v) if isinstance(v, (dict, list)) else v
                         for k, v in row.items()})
    return stream.getvalue().encode("utf-8")


def inventory(payloads, roles):
    return [{"path": path, "role": roles[path], "bytes": len(content),
             "sha256": sha256(content).hexdigest()} for path, content in sorted(payloads.items())]


def _name(name):
    require(isinstance(name, str) and len(name) <= 120, "Invalid dataset name")
    return name


def _validate_lineage(reality, baseline, evidence):
    validate_snapshot(reality)
    validate_baseline(baseline, evidence, reality)
    version = evidence["generator_version"]
    require(version in ("1", "2", "3"), "Unsupported documentation generator version")
    if version == "3":
        from .extended import extended_identity
        run = extended_identity(digest(reality), evidence["terminology_sha256"], evidence["assertion_profile_sha256"])
    else:
        run = str(uuid5(NAMESPACE_URL, f"dali-doc:{version}:{digest(reality)}:{evidence['terminology_sha256']}"))
    require(run == baseline["documentation_run_id"], "Documentation identity does not match lineage")


def _research_metadata(reality, baseline, evidence, reality_name):
    return {"reality_name": _name(reality_name), "reality_run_id": evidence["reality_run_id"],
            "reality_sha256": digest(reality), "generator_version": evidence["generator_version"],
            "source_revision": reality["generation"].get("source_revision"),
            "source_dirty": reality["generation"].get("source_dirty"),
            "terminology_sha256": evidence["terminology_sha256"],
            "documentation_evidence_sha256": digest(evidence)}


def create_package(baseline, name, *, reality=None, evidence=None, reality_name=None):
    """Full research export if both reality and evidence are supplied; otherwise clinical-only."""
    validate_references(index_records(baseline, "documentation_run_id"))
    research = reality is not None or evidence is not None
    require(not research or (reality is not None and evidence is not None),
            "Research package requires both reality and evidence")
    payloads = {CLINICAL_PATH: json_bytes(baseline),
                README: (RESEARCH_README if research else CLINICAL_README).encode("utf-8")}
    roles = {CLINICAL_PATH: "clinical", README: "instructions"}
    manifest = {"schema_version": 1, "package_type": "research" if research else "clinical-only",
                "clinical_name": _name(name), "documentation_run_id": baseline["documentation_run_id"],
                "documentation_sha256": digest(baseline), "record_counts": {t: len(baseline[t]) for t in snapshot_tables(baseline)},
                "exported_at": datetime.now(timezone.utc).isoformat()}
    if research:
        _validate_lineage(reality, baseline, evidence)
        manifest.update(_research_metadata(reality, baseline, evidence, reality_name or ""))
        payloads[REALITY_PATH], payloads[EVIDENCE_PATH] = json_bytes(reality), json_bytes(evidence)
        roles.update({REALITY_PATH: "research-only-reality", EVIDENCE_PATH: "evaluation-only"})
        for table in snapshot_tables(baseline):
            path = f"tables/{table}.csv"
            payloads[path] = csv_bytes(table, baseline[table], baseline['schema_version'])
            roles[path] = "clinical-projection"
    manifest["files"] = inventory(payloads, roles)
    payloads[MANIFEST] = json_bytes(manifest)
    require(sum(map(len, payloads.values())) <= MAX_BYTES, "Package exceeds 128 MiB uncompressed limit")
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
        for path, data in sorted(payloads.items()):
            archive.writestr(path, data)
    require(out.tell() <= MAX_BYTES, "Package exceeds 128 MiB compressed limit")
    return out.getvalue()


def _read_json(data):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, "Duplicate JSON key")
            result[k] = v
        return result
    return json.loads(data, object_pairs_hook=pairs)


def require_import_type(data, expected):
    """Read only a bounded manifest to route import errors; not package validation."""
    require(len(data) <= MAX_BYTES, "Package exceeds 128 MiB compressed limit")
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        paths = [entry.filename for entry in entries]
        require(len(paths) == len(set(paths)) and MANIFEST in paths,
                "Unexpected or duplicate package paths")
        require(sum(entry.file_size for entry in entries) <= MAX_BYTES,
                "Package exceeds 128 MiB uncompressed limit")
        manifest = _read_json(archive.read(MANIFEST))
    kind = manifest.get("package_type")
    if kind == expected:
        return
    if kind == "experiment-research":
        raise ValueError("Experiment research package: use Experiments > Datasets > Restore experiment research package.")
    if kind == "research":
        raise ValueError("Clinical research package: use Clinical Workflow > Datasets > Import research package.")
    if kind in ("clinical-only", "experiment-clinical-only"):
        raise ValueError("Clinical-only packages cannot restore research lineage. Select a research ZIP.")
    raise ValueError("Unsupported package format")


def inspect_package(data):
    """Validate archive paths, bounded sizes, file hashes, canonical lineage and projections.
    Never extract to the filesystem or execute package contents.
    """
    require(len(data) <= MAX_BYTES, "Package exceeds 128 MiB compressed limit")
    allowed = {README, MANIFEST, CLINICAL_PATH, REALITY_PATH, EVIDENCE_PATH,
               *(f"tables/{t}.csv" for t in EXTENDED_TABLES)}
    with ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        paths = [e.filename for e in entries]
        require(len(paths) == len(set(paths)) and set(paths) <= allowed and MANIFEST in paths,
                "Unexpected or duplicate package paths")
        require(sum(e.file_size for e in entries) <= MAX_BYTES, "Package exceeds 128 MiB uncompressed limit")
        manifest = _read_json(archive.read(MANIFEST))
        require(manifest["schema_version"] == 1 and manifest["package_type"] in ("research", "clinical-only"),
                "Unsupported package format")
        research = manifest["package_type"] == "research"
        table_names = manifest["record_counts"]
        require(set(table_names) in (set(TABLES), set(EXTENDED_TABLES)), "Unsupported record inventory")
        tables = EXTENDED_TABLES if "recorded_conditions" in table_names else TABLES
        roles = {README: "instructions", CLINICAL_PATH: "clinical"}
        if research:
            roles.update({REALITY_PATH: "research-only-reality", EVIDENCE_PATH: "evaluation-only",
                          **{f"tables/{t}.csv": "clinical-projection" for t in tables}})
        require(set(paths) == set(roles) | {MANIFEST}, "Package file set mismatch")
        payloads = {path: archive.read(path) for path in roles}
        require(manifest["files"] == inventory(payloads, roles), "Package file inventory or checksum mismatch")
    baseline = _read_json(payloads[CLINICAL_PATH])
    validate_references(index_records(baseline, "documentation_run_id"))
    _name(manifest["clinical_name"])
    require(manifest["documentation_run_id"] == baseline["documentation_run_id"]
            and manifest["documentation_sha256"] == digest(baseline)
            and manifest["record_counts"] == {t: len(baseline[t]) for t in snapshot_tables(baseline)},
            "Clinical manifest identity, checksum or count mismatch")
    common = {"schema_version", "package_type", "clinical_name", "documentation_run_id",
              "documentation_sha256", "record_counts", "exported_at", "files"}
    datetime.fromisoformat(manifest["exported_at"])
    if not research:
        require(set(manifest) == common, "Unexpected clinical-only manifest fields")
        require(payloads[README] == CLINICAL_README.encode("utf-8"), "Unexpected package instructions")
        return manifest, baseline, None, None
    reality, evidence = _read_json(payloads[REALITY_PATH]), _read_json(payloads[EVIDENCE_PATH])
    _validate_lineage(reality, baseline, evidence)
    expected = _research_metadata(reality, baseline, evidence, manifest["reality_name"])
    require(set(manifest) == common | set(expected) and all(manifest[k] == v for k,v in expected.items()),
            "Research manifest lineage mismatch")
    require(payloads[README] == RESEARCH_README.encode("utf-8"), "Unexpected package instructions")
    for t in snapshot_tables(baseline):
        require(payloads[f"tables/{t}.csv"] == csv_bytes(t, baseline[t], baseline['schema_version']), "CSV projection mismatch")
    return manifest, baseline, reality, evidence


def export_package(db, run_id, *, clinical_only=False):
    baseline, evidence = export_documentation(run_id, db)
    row = next(r for r in clinical_registry(db) if r["run_id"] == run_id)
    if clinical_only:
        return create_package(baseline, clinical_name(row))
    reality = export_snapshot(evidence["reality_run_id"], db)
    source = next(r for r in dataset_registry(db) if r["run_id"] == evidence["reality_run_id"])
    return create_package(baseline, clinical_name(row), reality=reality, evidence=evidence,
                          reality_name=dataset_name(source))


def import_package(db, data):
    require_import_type(data, 'research')
    manifest, baseline, reality, evidence = inspect_package(data)
    require(reality is not None, "Clinical-only packages cannot restore research lineage")
    rid, did = manifest["reality_run_id"], manifest["documentation_run_id"]
    raw_rows = {r["run_id"]: r for r in dataset_registry(db)}
    doc_rows = {r["run_id"]: r for r in clinical_registry(db)}
    # Detect collisions before writes; each existing persistence API has its own transaction.
    if rid in raw_rows:
        require(export_snapshot(rid, db) == reality, "Existing reality conflicts with package")
    if did in doc_rows:
        require(export_documentation(did, db) == (baseline, evidence), "Existing documentation conflicts with package")
    raw_result = persist_snapshot(reality, db)
    doc_result = persist_documentation(baseline, evidence, db)
    # Preserve existing local names when reimporting a package.
    if not raw_rows.get(rid, {}).get("display_name"):
        save_dataset_name(db, rid, manifest["reality_name"])
    if not doc_rows.get(did, {}).get("display_name"):
        save_clinical_name(db, did, manifest["clinical_name"])
    return {"reality_run_id": rid, "documentation_run_id": did,
            "reality_imported": raw_result["imported"], "documentation_imported": doc_result["imported"]}
