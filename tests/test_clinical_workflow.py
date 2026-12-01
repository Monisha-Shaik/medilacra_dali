from copy import deepcopy
from collections import defaultdict
from io import BytesIO
from zipfile import ZipFile
from uuid import NAMESPACE_URL, uuid5
import json

import pytest

from clinical_registry import clinical_registry, save_clinical_name
from clinical_context import reconcile_selection
from dataset_registry import dataset_registry, save_dataset_name
from documentation.chart import chart_history, identity_context
from documentation.generators import generate_documentation, digest, TABLES
from documentation.attachment import attach_documentation
from documentation.templates import render
from documentation.packages import (create_package, inspect_package, export_package, import_package,
                                    CLINICAL_PATH, EVIDENCE_PATH, REALITY_PATH, MANIFEST)
from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot, export_snapshot
from storage_documentation import persist_documentation, export_documentation


@pytest.fixture
def snapshots():
    reality = generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30")
    baseline, evidence = generate_documentation(reality)
    return reality, baseline, evidence


def test_registry_names_and_lineage(tmp_path, snapshots):
    db = tmp_path / "dali.duckdb"
    reality, baseline, evidence = snapshots
    rid, did = evidence["reality_run_id"], evidence["documentation_run_id"]
    assert clinical_registry(db) == []
    persist_snapshot(reality, db)
    persist_documentation(baseline, evidence, db)
    row = clinical_registry(db, rid)[0]
    assert row["record_count"] == 45 and row["display_name"] is None
    save_clinical_name(db, did, "First clinical")
    save_clinical_name(db, did, "Renamed clinical")
    assert clinical_registry(db, rid)[0]["display_name"] == "Renamed clinical"
    assert export_documentation(did, db) == (baseline, evidence)
    assert reconcile_selection(None, clinical_registry(db), rid) == did
    assert reconcile_selection(did, clinical_registry(db), "other") is None
    save_clinical_name(db, did, "")
    assert clinical_registry(db, rid)[0]["display_name"] is None


def test_chart_from_available_assertions(snapshots):
    reality, baseline, _ = snapshots
    before = deepcopy(baseline)
    patient = baseline["recorded_allergies"][0]["patient_id"]
    allergies, meds, visits, admins = chart_history(baseline, patient)
    assert len(allergies) == 1 and sum(m["Administrations"] for m in meds) == 3
    assert len(visits) == 3
    for visit, groups in visits.items():
        for row in groups.get("recorded_reactions", []):
            assert admins[row["administration_documentation_id"]]["encounter_id"] == visit
    context = identity_context(reality)
    assert set(context) == {"patients", "encounters"}
    assert set(context["patients"][patient]) == {"patient_name", "date_of_birth", "sex", "gender"}
    assert baseline == before
    cfg = {"schema_version": 1, "case_id": "missing", "default_attachment": "include",
           "operations": [{"operation": "omit_record", "entity": "recorded_outcomes",
                           "selector": {"outcome_type": "no_reaction"}, "expected_matches": 3}]}
    variant, _ = attach_documentation(baseline, cfg)
    _, _, visits, _ = chart_history(variant, patient)
    assert sum(len(g.get("recorded_outcomes", [])) for g in visits.values()) == 2


def note_render(snapshot, note):
    index = {r["documentation_id"]: (t,r) for t in TABLES for r in snapshot[t]}
    groups = {t: [] for t in TABLES if t != "clinical_notes"}
    for section in note["sections"]:
        for id_ in section["documentation_ids"]:
            t, row = index[id_]
            groups[t].append(row)
    return render(groups)


def test_shared_renderer_and_version(snapshots):
    reality, baseline, evidence = snapshots
    assert evidence["generator_version"] == "2"
    assert baseline["documentation_run_id"] == str(uuid5(NAMESPACE_URL,
        f"dali-doc:2:{digest(reality)}:{evidence['terminology_sha256']}"))
    assert all(n["text"] == note_render(baseline,n) for n in baseline["clinical_notes"])
    cfg = {"schema_version": 1, "case_id": "missing", "default_attachment": "include",
           "operations": [{"operation": "omit_record", "entity": "recorded_outcomes",
                           "selector": {"outcome_type": "no_reaction"}, "expected_matches": 3}]}
    variant, ev = attach_documentation(baseline, cfg)
    assert ev["engine_version"] == "2"
    assert len(ev["changes"]) == 6
    assert all(n["text"] == note_render(variant,n) for n in variant["clinical_notes"])


def test_package_roundtrip(tmp_path, snapshots):
    raw, baseline, evidence = snapshots
    db = tmp_path / "dali.duckdb"
    rid, did = evidence["reality_run_id"], evidence["documentation_run_id"]
    persist_snapshot(raw, db)
    persist_documentation(baseline, evidence, db)
    save_dataset_name(db, rid, "Reality A")
    save_clinical_name(db, did, "Clinical A")
    data = export_package(db, did)
    m, b, r, e = inspect_package(data)
    assert (b,r,e) == (baseline,raw,evidence)
    assert len(m["files"]) == 10 and m["clinical_name"] == "Clinical A"
    target = tmp_path / "restored.duckdb"
    first = import_package(target, data)
    assert first["reality_imported"] and first["documentation_imported"]
    assert export_snapshot(rid,target) == raw
    assert export_documentation(did,target) == (baseline,evidence)
    assert dataset_registry(target)[0]["display_name"] == "Reality A"
    assert clinical_registry(target)[0]["display_name"] == "Clinical A"
    save_clinical_name(target,did,"Local rename")
    second = import_package(target,data)
    assert not second["reality_imported"] and not second["documentation_imported"]
    assert clinical_registry(target)[0]["display_name"] == "Local rename"


def test_clinical_only_excludes_evaluation(tmp_path, snapshots):
    _, baseline, _ = snapshots
    data = create_package(baseline, "Clinical")
    with ZipFile(BytesIO(data)) as z:
        assert set(z.namelist()) == {"README.md", MANIFEST, CLINICAL_PATH}
    manifest, b, raw, ev = inspect_package(data)
    assert b == baseline and raw is None and ev is None
    assert "reality_run_id" not in manifest and "terminology_sha256" not in manifest
    target = tmp_path / "dali.duckdb"
    with pytest.raises(ValueError, match="cannot restore"):
        import_package(target,data)
    assert not target.exists()


def rewrite_zip(data, path, content, extra=False):
    out = BytesIO()
    with ZipFile(BytesIO(data)) as old, ZipFile(out,"w") as new:
        for name in old.namelist():
            new.writestr(name, content if name == path and not extra else old.read(name))
        if extra:
            new.writestr(path,content)
    return out.getvalue()


def test_package_tamper_rejected_before_writes(tmp_path, snapshots):
    raw, baseline, ev = snapshots
    data = create_package(baseline,"Clinical",reality=raw,evidence=ev,reality_name="Reality")
    target = tmp_path / "dali.duckdb"
    with pytest.raises(ValueError,match="checksum"):
        import_package(target,rewrite_zip(data,CLINICAL_PATH,b"{}"))
    with pytest.raises(ValueError,match="paths"):
        import_package(target,rewrite_zip(data,"../untrusted",b"test",extra=True))
    with ZipFile(BytesIO(data)) as z:
        manifest = json.loads(z.read(MANIFEST))
    manifest["documentation_sha256"] = "invalid"
    with pytest.raises(ValueError,match="identity, checksum"):
        import_package(target,rewrite_zip(data,MANIFEST,json.dumps(manifest)))
    assert not target.exists()


def test_legacy_identity_is_exported_without_regeneration(tmp_path, snapshots, monkeypatch):
    import documentation.generators as generator
    raw, _, _ = snapshots
    # Exercise v1 identity/storage compatibility with a deliberately different
    # note template, without pretending to regenerate historical v1 source code.
    monkeypatch.setattr(generator,"GENERATOR_VERSION","1")
    monkeypatch.setattr(generator,"render_note",lambda *args: "Legacy fixture note")
    baseline, ev = generator.generate_documentation(raw)
    db = tmp_path / "dali.duckdb"
    persist_snapshot(raw,db)
    persist_documentation(baseline,ev,db)
    package = export_package(db,ev["documentation_run_id"])
    _, b, r, e = inspect_package(package)
    assert (b,r,e) == (baseline,raw,ev)
    assert all(n["text"] == "Legacy fixture note" for n in b["clinical_notes"])
