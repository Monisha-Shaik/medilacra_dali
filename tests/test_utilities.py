"""Regression coverage for B.4 read-only inspection."""
from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

import pytest

from documentation.generators import generate_documentation
from documentation.packages import export_package
from documentation.experiment_packages import export_experiment_package, ATTACHED
from documentation.experiments import preset_config
from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot
from storage_documentation import persist_documentation, persist_attachment
from utils.db import writer
from utilities import (database_catalog, table_query, example_queries, reference_entities,
                       terminology_catalog, filter_terminology, lineage_inventory, database_counts,
                       verify_lineage, inspect_archive, runtime_information, report_filename)
from workbench import select_query


@pytest.fixture
def stored(tmp_path):
    db=tmp_path/"inspection.duckdb"
    raw=generate(3,43,True,encounters_per_patient=3,as_of="2026-11-30")
    rid=persist_snapshot(raw,db)["run_id"]
    baseline,evidence=generate_documentation(raw)
    did=persist_documentation(baseline,evidence,db)["run_id"]
    aid=persist_attachment(did,preset_config("Missing outcome"),db)["run_id"]
    return db,raw,baseline,evidence,{"reality":rid,"clinical":did,"experiment":aid}


def test_missing_database_read_only(tmp_path):
    db=tmp_path/"missing.duckdb"
    assert database_catalog(db)==[]
    assert lineage_inventory(db)==[]
    assert list(database_counts(db).values())==[0,0,0,0]
    assert all(r["unavailable"] for r in example_queries([],{}))
    assert len(terminology_catalog(db)["catalog"]["entries"])==14
    assert len(reference_entities(db)["entities"]["medications"])==3
    assert runtime_information(db)["database_bytes"] is None
    assert not db.exists()


def test_catalog_and_quoted_identifiers(tmp_path):
    db=tmp_path/"odd catalog.duckdb"
    with writer(str(db)) as con:
        con.execute('CREATE TABLE "odd table" ("weird""column" INTEGER NOT NULL)')
        con.execute('INSERT INTO "odd table" VALUES (7)')
        con.execute('CREATE VIEW "odd view" AS SELECT * FROM "odd table"')
    catalog=database_catalog(db)
    entries={r["name"]:r for r in catalog}
    assert entries["odd table"]["columns"]==[{"name":'weird"column',"type":"INTEGER","nullable":"NO"}]
    assert entries["odd view"]["type"]=="VIEW"
    assert int(select_query(db,table_query(entries["odd table"]))[0].iloc[0,0])==7


def test_examples_execute_and_scope(stored):
    db,_,_,_,ids=stored
    # Same seed does not mean the same run.
    persist_snapshot(generate(1,43,True,as_of="2026-11-30"),db)
    examples={r["id"]:r for r in example_queries(database_catalog(db),ids)}
    assert len(examples)==8 and not any(r["unavailable"] for r in examples.values())
    for row in examples.values():
        frame,truncated=select_query(db,row["sql"])
        assert not truncated and len(frame)>0
        if row.get("scope"):
            assert ids[row["scope"]] in row["sql"]
    assert len(select_query(db,examples["patients"]["sql"])[0])==3
    assert list(select_query(db,examples["inventory"]["sql"])[0]["runs"])==[2,1,1,2]
    assert next(r for r in example_queries(database_catalog(db),{}) if r["id"]=="patients")["unavailable"]
    # Rendered SQL escapes literal values; handwritten queries are never filtered.
    escaped=next(r for r in example_queries(database_catalog(db),{"reality":"a'b"}) if r["id"]=="patients")
    assert "'a''b'" in escaped["sql"]
    assert len(select_query(db,"SELECT * FROM dali_reality.patients")[0])==4
    with pytest.raises(Exception):
        select_query(db,"SELECT * FROM read_csv_auto('/etc/passwd')")


def test_catalog_provenance(stored,monkeypatch):
    db,raw,_,evidence,ids=stored
    from documentation.terminology import Terminology
    from hl7_demo import medication_reference
    historical=reference_entities(db,ids["reality"])
    assert historical["entities"]["medications"]==raw["medications"]
    monkeypatch.setattr(medication_reference,"load_medications",lambda:{"new":{"medication_id":"new"}})
    assert reference_entities(db)["catalog_sha256"]!=historical["catalog_sha256"]
    saved=terminology_catalog(db,ids["clinical"])
    assert saved["catalog"]==evidence["terminology_catalog"]
    assert saved["catalog_sha256"]==evidence["terminology_sha256"]
    current=deepcopy(Terminology().catalog)
    current["entries"][0]["display"]="Local modified term"
    class LocalCatalog:
        catalog=current
    monkeypatch.setattr("documentation.terminology.Terminology",LocalCatalog)
    assert terminology_catalog(db)["catalog_sha256"]!=saved["catalog_sha256"]
    assert terminology_catalog(db,ids["clinical"])==saved
    entries=saved["catalog"]["entries"]
    assert len(filter_terminology(entries,role="ingredient",search="ibuprofen"))==1
    assert filter_terminology(entries,system="not a system")==[]


def test_lineage_and_projection_tampering(stored):
    db,_,_,_,ids=stored
    original=db.read_bytes()
    assert list(database_counts(db).values())==[1,1,1,2]
    for kind,n in (("reality",1),("clinical",2),("experiment",3)):
        report=verify_lineage(db,kind,ids[kind])
        assert report["status"]=="verified" and len(report["checks"])==n
        assert report["verified_at"].endswith("Z")
    assert db.read_bytes()==original
    with writer(str(db)) as con:
        con.execute("UPDATE dali_reality.patients SET patient_name='tampered' WHERE run_id=?",[ids["reality"]])
    with pytest.raises(ValueError,match="Reality SQL projection mismatch: patients"):
        verify_lineage(db,"experiment",ids["experiment"])


def test_clinical_projection_tampering(stored):
    db,_,_,_,ids=stored
    with writer(str(db)) as con:
        con.execute("UPDATE dali_experiment.records SET payload='{}' WHERE run_id=?",[ids["experiment"]])
    with pytest.raises(ValueError,match="Stored record projection mismatch"):
        verify_lineage(db,"experiment",ids["experiment"])


def test_all_package_types_without_restoration(stored):
    db,_,_,_,ids=stored
    before=db.read_bytes()
    for exporter,kind in ((export_package,"clinical"),(export_experiment_package,"experiment")):
        run=ids[kind]
        for only in (True,False):
            data=exporter(db,run,clinical_only=only)
            result=inspect_archive(data)
            expected=("experiment-" if kind=="experiment" else "")+("clinical-only" if only else "research")
            assert result["package_type"]==expected
            assert result["verified_at"].endswith("Z")
            checks={r["check"]:r["status"] for r in result["checks"]}
            assert checks["Source reality and documentation lineage"]==("not applicable" if only else "verified")
            assert checks["Stored mutation evidence internally consistent"]==("verified" if kind=="experiment" and not only else "not applicable")
            assert checks["Payload byte counts and SHA-256 hashes"]=="verified"
    assert db.read_bytes()==before


def test_package_tampering_and_dispatch(stored):
    db,_,_,_,ids=stored
    data=export_experiment_package(db,ids["experiment"])
    out=BytesIO()
    with ZipFile(BytesIO(data)) as old,ZipFile(out,"w") as new:
        for name in old.namelist():
            new.writestr(name,b"{}" if name==ATTACHED else old.read(name))
    with pytest.raises(ValueError,match="checksum"):
        inspect_archive(out.getvalue())
    out=BytesIO()
    with ZipFile(out,"w") as archive:
        archive.writestr("manifest.json",'{"package_type":"unknown"}')
    with pytest.raises(ValueError,match="Unsupported package type"):
        inspect_archive(out.getvalue())


def test_runtime_diagnostics(stored,monkeypatch):
    db,_,_,_,_=stored
    monkeypatch.setenv("DALI_SECRET_TEST","DO_NOT_EXPORT_THIS")
    info=runtime_information(db)
    assert info["running_documentation_generator"]["version"]=="2"
    assert info["running_attachment_engine"]["version"]=="2"
    assert info["database_bytes"]==db.stat().st_size
    assert info["observed_at"].endswith("Z")
    assert "repository_revision_on_disk" in info
    assert "DO_NOT_EXPORT_THIS" not in str(info)

def test_report_filename_uses_observation_time():
    stamp = "2026-12-02T16:26:51.123456Z"
    expected = "dali-lineage-verification-20261202T162651123456Z.json"
    assert report_filename("dali-lineage-verification", stamp) == expected
    assert report_filename("dali-lineage-verification", stamp) == expected
    assert report_filename("dali-lineage-verification", "2026-12-02T11:26:51.123456-05:00") == expected
    with pytest.raises(ValueError):
        report_filename("dali-lineage-verification", "2026-12-02T16:26:51")
