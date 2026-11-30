from hl7_demo.inspect_reality import generate
from storage_dali import persist_snapshot
from workbench import available_runs, entity_frame, run_counts, select_query

import pytest


def test_empty_workbench(tmp_path):
    assert available_runs(tmp_path / "missing.duckdb") == []


def test_run_scoped_explorer_and_query(tmp_path):
    db = tmp_path / "dali.duckdb"
    snapshot = generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30",
                        config_overrides={"self_administration_probability": 1})
    run = persist_snapshot(snapshot, db)["run_id"]
    other = persist_snapshot(generate(1, 43, True, as_of="2026-11-30"), db)["run_id"]
    assert len(available_runs(db)) == 2
    assert run_counts(db, run)["medication_outcomes"] == 9
    assert run_counts(db, other)["medication_outcomes"] == 1
    patient = snapshot["patients"][0]["patient_id"]
    history = entity_frame(db, run, "exposure_history", patient_id=patient)
    assert len(history) == 3
    assert set(history.run_id) == {run}
    assert set(history.administration_actor_type) == {"patient"}
    assert set(history.outcome_type) == {"allergic_reaction", "nonallergic_reaction", "no_reaction"}
    df, truncated = select_query(db, "SELECT * FROM dali_reality.exposure_history", 2)
    assert len(df) == 2 and truncated
    for sql in ("DELETE FROM dali_reality.patients", "SELECT 1; SELECT 2", "CREATE TABLE x(i INT)"):
        with pytest.raises(ValueError, match="exactly one SELECT"):
            select_query(db, sql)
    with pytest.raises(ValueError, match="Unknown entity"):
        entity_frame(db, run, "patients; DROP TABLE patients")
