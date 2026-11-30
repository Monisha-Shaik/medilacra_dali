from copy import deepcopy
from uuid import uuid4

import duckdb
import pytest

from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot, export_snapshot, list_runs, TABLES
from storage_duckdb_entities import init_db, upsert_patient
from utils.db import reader


@pytest.fixture
def snapshot():
    return generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30")


def test_roundtrip_and_history(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    result = persist_snapshot(snapshot, db)
    run = result["run_id"]
    assert result["imported"] and result["counts"]["medication_outcomes"] == 9
    assert export_snapshot(run, db) == snapshot
    with reader(db_path=str(db)) as con:
        for table in TABLES:
            assert con.execute(f"SELECT count(*) FROM dali.dali_reality.{table} WHERE run_id=?", [run]).fetchone()[0] == len(snapshot[table])
        assert con.execute("""SELECT outcome_type,count(*) FROM dali.dali_reality.exposure_history
                              WHERE run_id=? GROUP BY outcome_type ORDER BY outcome_type""", [run]).fetchall() == [
            ("allergic_reaction", 3), ("no_reaction", 3), ("nonallergic_reaction", 3)]
        assert con.execute("""SELECT count(*) FROM dali.dali_reality.exposure_history
            WHERE run_id=? AND outcome_type='nonallergic_reaction' AND reaction_name='Nausea'""", [run]).fetchone()[0] == 3
        p = snapshot["patients"][0]
        assert con.execute("SELECT gender, ethnicity, language, zip_code FROM dali.dali_reality.patients WHERE run_id=? AND patient_id=?",
                           [run, p["patient_id"]]).fetchone() == tuple(p[k] for k in ("gender", "ethnicity", "language", "zip_code"))


def test_idempotence_and_conflicting_run(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    first = persist_snapshot(snapshot, db)
    second = persist_snapshot(snapshot, db)
    assert not second["imported"] and first["run_id"] == second["run_id"]
    assert first["snapshot_sha256"] == second["snapshot_sha256"]
    changed = deepcopy(snapshot)
    changed["patients"][0]["patient_name"] = "DIFFERENT, PATIENT"
    with pytest.raises(ValueError, match="Run ID already exists"):
        persist_snapshot(changed, db)
    assert len(list_runs(db)) == 1
    assert export_snapshot(first["run_id"], db) == snapshot


def test_independent_runs_can_share_raw_ids(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    first = persist_snapshot(snapshot, db)
    other = deepcopy(snapshot)
    other["generation"]["run_id"] = str(uuid4())
    other["patients"][0]["patient_name"] = "OTHER, PATIENT"
    second = persist_snapshot(other, db)
    assert first["run_id"] != second["run_id"]
    assert len(list_runs(db)) == 2
    assert export_snapshot(first["run_id"], db) == snapshot
    assert export_snapshot(second["run_id"], db) == other
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT count(*) FROM dali.dali_reality.exposure_history").fetchone()[0] == 18
        assert con.execute("SELECT count(*) FROM dali.dali_reality.patients WHERE patient_id=?",
                           [snapshot["patients"][0]["patient_id"]]).fetchone()[0] == 2


def test_legacy_longitudinal_snapshot_identity(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    for field in ("run_id", "source_revision", "source_dirty"):
        snapshot["generation"].pop(field, None)
    result = persist_snapshot(snapshot, db)
    assert result["run_id"] == "sha256:" + result["snapshot_sha256"]
    assert not persist_snapshot(snapshot, db)["imported"]
    assert list_runs(db)[0]["source_revision"] is None
    assert export_snapshot(result["run_id"], db) == snapshot


def test_broken_relationship_rejected(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    first = persist_snapshot(snapshot, db)
    corrupt = deepcopy(snapshot)
    corrupt["generation"]["run_id"] = str(uuid4())
    corrupt["medication_administrations"][0]["order_id"] = "missing"
    with pytest.raises(ValueError, match="Unresolved"):
        persist_snapshot(corrupt, db)
    corrupt = deepcopy(snapshot)
    corrupt["generation"]["run_id"] = str(uuid4())
    corrupt["medication_outcomes"].pop()
    with pytest.raises(ValueError, match="Incomplete exposure"):
        persist_snapshot(corrupt, db)
    assert len(list_runs(db)) == 1
    assert export_snapshot(first["run_id"], db) == snapshot


def test_database_constraint_failure_rolls_back_every_table(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    first = persist_snapshot(snapshot, db)
    broken = deepcopy(snapshot)
    broken["generation"]["run_id"] = str(uuid4())
    # The relationship validator accepts distinct encounter IDs, but the DB enforces
    # patient+visit uniqueness. Failure occurs after inserting the run and catalogs.
    broken["encounters"][1]["visit_number"] = broken["encounters"][0]["visit_number"]
    with pytest.raises(duckdb.ConstraintException):
        persist_snapshot(broken, db)
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT count(*) FROM dali.dali_reality.generation_runs").fetchone()[0] == 1
        for table in TABLES:
            assert con.execute(f"SELECT count(*) FROM dali.dali_reality.{table}").fetchone()[0] == len(snapshot[table])
    assert export_snapshot(first["run_id"], db) == snapshot


def test_existing_mediLacra_storage_unchanged(tmp_path, snapshot):
    db = tmp_path / "dali.duckdb"
    init_db(str(db))
    upsert_patient({"patient_id": snapshot["patients"][0]["patient_id"], "patient_name": "LEGACY"}, str(db))
    persist_snapshot(snapshot, db)
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT patient_name FROM main.patients").fetchone()[0] == "LEGACY"
        assert con.execute("SELECT count(*) FROM dali.dali_reality.patients").fetchone()[0] == 3


def test_empty_exposure_population(tmp_path):
    db = tmp_path / "dali.duckdb"
    config = tmp_path / "config.json"
    config.write_text('{"orders_per_encounter":[0,0],"allergy_probability":0}')
    data = generate(2, 43, False, encounters_per_patient=2, as_of="2026-11-30", config_path=config)
    result = persist_snapshot(data, db)
    assert result["counts"]["medication_outcomes"] == 0
    assert export_snapshot(result["run_id"], db) == data
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT count(*) FROM dali.dali_reality.exposure_history").fetchone()[0] == 0


def test_catalog_name_independent(tmp_path, snapshot):
    db = tmp_path / "renamed data.duckdb"
    result = persist_snapshot(snapshot, db)
    assert export_snapshot(result["run_id"], db) == snapshot
    assert not persist_snapshot(snapshot, db)["imported"]
    with reader(db_path=str(db)) as con:
        assert con.execute('SELECT count(*) FROM "renamed data".dali_reality.exposure_history').fetchone()[0] == 9


def test_reserved_catalog_rejected(tmp_path, snapshot):
    db = tmp_path / "dali_reality.duckdb"
    with pytest.raises(ValueError, match="Database catalog must not be named dali_reality"):
        persist_snapshot(snapshot, db)
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema='dali_reality'").fetchone()[0] == 0


def test_legacy_schema_not_silently_hidden(tmp_path, snapshot):
    db = tmp_path / "older.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE SCHEMA dali")
        con.execute("CREATE TABLE dali.generation_runs (run_id TEXT)")
        con.execute("INSERT INTO dali.generation_runs VALUES ('old-run')")
    with pytest.raises(ValueError, match="Legacy DALI persistence schema"):
        persist_snapshot(snapshot, db)
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT run_id FROM dali.generation_runs").fetchone()[0] == "old-run"
