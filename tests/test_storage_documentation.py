import copy
import json

import pytest

from documentation.generators import generate_documentation, digest
from documentation.attachment import attach_documentation
from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot, export_snapshot
from storage_documentation import (persist_documentation, persist_attachment, list_runs,
                                   export_documentation, export_attachment)
from utils.db import reader


@pytest.fixture
def stored(tmp_path):
    db = tmp_path / "dali.duckdb"
    reality = generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30")
    result = persist_snapshot(reality, db)
    baseline, evidence = generate_documentation(reality)
    return db, reality, result["run_id"], baseline, evidence


def configuration(case="control", operations=None):
    return {"schema_version": 1, "case_id": case, "default_attachment": "include", "operations": operations or []}


def test_persistence_roundtrip_and_idempotency(stored):
    db, raw, rid, baseline, evidence = stored
    assert list_runs("documentation", db) == []
    d = persist_documentation(baseline, evidence, db)
    assert d["imported"] and sum(d["counts"].values()) == 45
    assert not persist_documentation(baseline, evidence, db)["imported"]
    assert export_documentation(d["run_id"], db) == (baseline, evidence)
    cfg = configuration()
    result = persist_attachment(d["run_id"], cfg, db)
    assert result["imported"] and not persist_attachment(d["run_id"], cfg, db)["imported"]
    assert export_attachment(result["run_id"], db) == attach_documentation(baseline, cfg)
    assert export_snapshot(rid, db) == raw
    with reader(db_path=str(db)) as con:
        assert con.execute("SELECT count(*) FROM dali_documentation.records").fetchone()[0] == 45
        assert con.execute("SELECT count(*) FROM dali_experiment.records").fetchone()[0] == 45
        assert con.execute("SELECT count(*) FROM dali_evidence.manifests").fetchone()[0] == 2


def test_multiple_variants(stored):
    db, raw, rid, baseline, evidence = stored
    d = persist_documentation(baseline, evidence, db)
    first = persist_attachment(d["run_id"], configuration(), db)
    second = persist_attachment(d["run_id"], configuration("missing", [{
        "entity": "recorded_outcomes", "selector": {"outcome_type": "no_reaction"},
        "operation": "omit_record", "expected_matches": 3}]), db)
    assert first["run_id"] != second["run_id"]
    assert second["counts"]["recorded_outcomes"] == 6
    assert len(list_runs("attachment", db)) == 2
    assert export_documentation(d["run_id"], db) == (baseline, evidence)
    assert export_snapshot(rid, db) == raw


def test_reject_bad_provenance(stored):
    db, raw, rid, baseline, evidence = stored
    bad = copy.deepcopy(evidence)
    bad["documentation_sha256"] = "invalid"
    with pytest.raises(ValueError, match="checksum"):
        persist_documentation(baseline, bad, db)
    bad = copy.deepcopy(evidence)
    bad["links"][0]["sources"][0]["id"] = "invalid"
    with pytest.raises(ValueError, match="Unresolved reality provenance"):
        persist_documentation(baseline, bad, db)
    assert list_runs("documentation", db) == []
    persist_documentation(baseline, evidence, db)
    changed = copy.deepcopy(baseline)
    changed["recorded_allergies"][0]["clinical_status"] = "resolved"
    changed_ev = {**evidence, "documentation_sha256": digest(changed)}
    with pytest.raises(ValueError, match="different content"):
        persist_documentation(changed, changed_ev, db)
    assert export_documentation(baseline["documentation_run_id"], db) == (baseline, evidence)


def test_bad_attachment_is_not_persisted(stored):
    db, _, _, baseline, evidence = stored
    d = persist_documentation(baseline, evidence, db)
    with pytest.raises(ValueError, match="expected 1 matches"):
        persist_attachment(d["run_id"], configuration("invalid", [{
            "entity": "recorded_allergies", "selector": {}, "operation": "omit_record"}]), db)
    assert list_runs("attachment", db) == []
