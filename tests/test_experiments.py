"""Checkpoint B.3: configuration, approval, evidence and lineage regression tests."""
from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile
from uuid import uuid5, NAMESPACE_URL

import pytest

from clinical_context import reconcile_selection
from documentation.attachment import attach_documentation
from documentation.experiments import (preset_config, preview_experiment, apply_preview,
                                       scalar_fields, comparison_counts, PRESETS)
from documentation.experiment_evidence import validate_attachment_evidence
from documentation.experiment_packages import (export_experiment_package, import_experiment_package,
        inspect_experiment_package, create_experiment_package, ATTACHED, MANIFEST)
from documentation.generators import generate_documentation, digest
from experiment_registry import experiment_registry, save_experiment_name
from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot, export_snapshot
from storage_documentation import (persist_documentation, export_documentation, export_attachment,
                                   list_runs)


@pytest.fixture
def stored(tmp_path):
    db=tmp_path/"dali.duckdb"
    raw=generate(3,43,True,encounters_per_patient=3,as_of="2026-11-30")
    baseline,doc=generate_documentation(raw)
    persist_snapshot(raw,db)
    persist_documentation(baseline,doc,db)
    return db,raw,baseline,doc


def test_presets_calibrate_and_leave_fixtures_intact(stored):
    db,raw,baseline,doc=stored
    original=deepcopy(baseline)
    for name in PRESETS:
        config=preset_config(name)
        preview=preview_experiment(baseline,config)
        assert (preview["variant"],preview["evidence"])==attach_documentation(baseline,preview["configuration"])
        assert config==preset_config(name)
    assert baseline==original
    assert list_runs("attachment",db)==[]


def test_sequential_matches_and_zero_match(stored):
    _,_,baseline,_=stored
    config=preset_config("Custom")
    config["operations"]=[
        {"operation":"duplicate_record","entity":"recorded_allergies","selector":{"substance.code":"5640"}},
        {"operation":"omit_field","entity":"recorded_allergies","selector":{"substance.code":"5640"},
         "field":"verification_status"}]
    preview=preview_experiment(baseline,config)
    assert [m["matches"] for m in preview["matches"]]==[1,2]
    assert [op["expected_matches"] for op in preview["configuration"]["operations"]]==[1,2]
    config["operations"].append({"operation":"omit_record","entity":"recorded_allergies",
                                 "selector":{"substance.code":"not present"}})
    with pytest.raises(ValueError,match="zero records"):
        preview_experiment(baseline,config)


def test_approval_identity_and_names(stored):
    db,raw,baseline,doc=stored
    source=doc["documentation_run_id"]
    cfg=preset_config("Missing outcome")
    preview=preview_experiment(baseline,cfg)
    with pytest.raises(ValueError,match="stale"):
        apply_preview(db,source,preset_config("Control"),preview)
    assert experiment_registry(db)==[]
    result=apply_preview(db,source,cfg,preview)
    run=result["run_id"]
    assert result["imported"]
    assert not apply_preview(db,source,cfg,preview)["imported"]
    assert export_attachment(run,db)==(preview["variant"],preview["evidence"])
    assert comparison_counts(baseline,preview["evidence"])=={"Added":0,"Removed":3,"Modified":3,"Unchanged":39}
    first=experiment_registry(db,source)[0]
    assert first["record_count"]==42 and first["changed_count"]==6
    save_experiment_name(db,run,"Renamed")
    row=experiment_registry(db,source)[0]
    assert row["display_name"]=="Renamed"
    assert row["snapshot_sha256"]==first["snapshot_sha256"] and row["evidence_sha256"]==first["evidence_sha256"]
    assert reconcile_selection(run,experiment_registry(db),source)==run
    assert reconcile_selection(run,experiment_registry(db),"other")==None
    assert export_documentation(source,db)==(baseline,doc)
    assert export_snapshot(doc["reality_run_id"],db)==raw


def test_selector_types():
    fields=scalar_fields([{"dose":1,"nested":{"code":"1"}},{"dose":1.0},{"dose":True}])
    assert [type(v) for v in fields["dose"]]==[int,float,bool]
    assert fields["nested.code"]==["1"]


def test_package_restore_and_clinical_boundary(stored,tmp_path):
    db,raw,baseline,doc=stored
    cfg=preset_config("Missing outcome")
    preview=preview_experiment(baseline,cfg)
    run=apply_preview(db,doc["documentation_run_id"],cfg,preview)["run_id"]
    save_experiment_name(db,run,"Missing outcomes")
    package=export_experiment_package(db,run)
    manifest,variant,b,r,d,e=inspect_experiment_package(package)
    assert (variant,b,r,d,e)==(preview["variant"],baseline,raw,doc,preview["evidence"])
    target=tmp_path/"restored.duckdb"
    assert import_experiment_package(target,package)["attachment_imported"]
    assert export_attachment(run,target)==(variant,e)
    save_experiment_name(target,run,"Local name")
    assert not import_experiment_package(target,package)["attachment_imported"]
    assert experiment_registry(target)[0]["display_name"]=="Local name"
    only=export_experiment_package(db,run,clinical_only=True)
    with ZipFile(BytesIO(only)) as archive:
        assert set(archive.namelist())=={"README.md",MANIFEST,ATTACHED}
    m,*rest=inspect_experiment_package(only)
    assert rest==[variant,None,None,None,None]
    assert "documentation_run_id" not in m
    with pytest.raises(ValueError,match="cannot restore"):
        import_experiment_package(tmp_path/"clinical-only.duckdb",only)


def test_historical_stored_variant_not_replayed(stored,tmp_path,monkeypatch):
    db,raw,baseline,doc=stored
    # Simulate the version boundary without claiming to reproduce old source.
    import documentation.attachment as engine
    with monkeypatch.context() as legacy:
        legacy.setattr(engine,"ENGINE_VERSION","1")
        legacy.setattr(engine,"render",lambda groups:"Historical note text")
        variant,ev=engine.attach_documentation(baseline,preset_config("Missing outcome"))
    assert ev["engine_version"]=="1"
    package=create_experiment_package(variant,"Historical",baseline=baseline,reality=raw,
                                      documentation_evidence=doc,mutation_evidence=ev)
    target=tmp_path/"historical.duckdb"
    result=import_experiment_package(target,package)
    assert export_attachment(result["attachment_run_id"],target)==(variant,ev)
    assert any(n["text"]=="Historical note text" for n in variant["clinical_notes"])


def test_inconsistent_audit_and_tampered_archive(stored,tmp_path):
    db,raw,baseline,doc=stored
    cfg=preset_config("Missing outcome")
    preview=preview_experiment(baseline,cfg)
    bad=deepcopy(preview["evidence"])
    bad["operations"][0]["before"]["information_source"]="fabricated"
    with pytest.raises(ValueError,match="preceding state"):
        validate_attachment_evidence(baseline,preview["variant"],bad,raw)
    run=apply_preview(db,doc["documentation_run_id"],cfg,preview)["run_id"]
    data=export_experiment_package(db,run)
    out=BytesIO()
    with ZipFile(BytesIO(data)) as old, ZipFile(out,"w") as new:
        for name in old.namelist():
            new.writestr(name,b"{}" if name==ATTACHED else old.read(name))
    target=tmp_path/"tampered.duckdb"
    with pytest.raises(ValueError,match="checksum"):
        import_experiment_package(target,out.getvalue())
    assert not target.exists()


def test_configuration_labels_and_readable_differences():
    from documentation.experiments import configuration_label, custom_config, describe_operation, changed_fields
    control=preset_config("Control")
    assert configuration_label(control)=="Control"
    control["default_attachment"]="exclude"
    assert configuration_label(control)=="Custom"
    assert custom_config(control)["case_id"]=="custom"
    cfg=preset_config("Missing outcome")
    cfg["operations"][0]["expected_matches"]=17
    assert configuration_label(cfg)=="Missing outcome"
    assert "No reaction" in describe_operation(cfg["operations"][0])
    assert changed_fields({"before":{"x":None,"y":"a"},"after":{"y":"b"}})==[
        ("x","null","(field absent)"),("y","a","b")]
