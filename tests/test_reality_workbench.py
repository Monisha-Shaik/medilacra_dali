from copy import deepcopy
from hashlib import sha256

import pytest

from dataset_registry import dataset_registry, dataset_label, save_dataset_name
from reality_settings import default_draft, draft_from_snapshot, validate_draft, population_preview
from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot, export_snapshot, canonical_json


def test_default_reality_draft_and_preview():
    draft = default_draft()
    cfg = validate_draft(draft)
    assert draft["count"] == 3 and draft["exercise"] and draft["seed"] == 43
    assert population_preview(3, cfg, True) == {
        "Patients": 3, "Encounters": 9, "Susceptibilities": 3,
        "Administrations": 9, "Allergic reactions": 3,
        "Nonallergic reactions": 3, "No-reaction outcomes": 3}
    assert population_preview(3, cfg, False) == {"Patients": 3, "Encounters": 9}
    cfg["encounters_per_patient"] = 4
    assert population_preview(2, cfg, True)["Allergic reactions"] == 4


def test_draft_validation_and_reload():
    reality = generate(2, 44, True, encounters_per_patient=3, as_of="2026-11-30T12:34:56")
    original = deepcopy(reality)
    draft = draft_from_snapshot(reality, "Exercise")
    assert draft["count"] == 2 and draft["seed"] == 44 and draft["exercise"]
    assert draft["cutoff"] == "2026-11-30 12:34:56"
    assert validate_draft(draft) == reality["generation"]["config"]
    draft["config"]["history_days"] = 99
    assert reality == original
    draft["count"] = 1000
    draft["config"]["encounters_per_patient"] = 30
    with pytest.raises(ValueError, match="Workbench limit"):
        validate_draft(draft)


def test_registry_names_do_not_change_reality(tmp_path):
    db = tmp_path / "dali.duckdb"
    assert dataset_registry(db) == []
    snapshot = generate(1, 43, True, encounters_per_patient=3, as_of="2026-11-30")
    result = persist_snapshot(snapshot, db)
    run = result["run_id"]
    before = dataset_registry(db)[0]
    assert before["display_name"] is None and before["encounters_per_patient"] == 3
    save_dataset_name(db, run, "First experiment")
    assert dataset_label(dataset_registry(db)[0]).startswith("First experiment")
    save_dataset_name(db, run, "Renamed experiment")
    after = dataset_registry(db)[0]
    assert after["display_name"] == "Renamed experiment"
    assert after["run_id"] == before["run_id"]
    assert after["snapshot_sha256"] == before["snapshot_sha256"] == result["snapshot_sha256"]
    assert sha256(canonical_json(export_snapshot(run, db)).encode()).hexdigest() == result["snapshot_sha256"]
    assert export_snapshot(run, db) == snapshot
    assert not persist_snapshot(snapshot, db)["imported"]
    save_dataset_name(db, run, "")
    assert dataset_registry(db)[0]["display_name"] is None
    with pytest.raises(ValueError, match="Unknown reality"):
        save_dataset_name(db, "not-a-run", "Missing")
