from copy import deepcopy
from io import BytesIO
from zipfile import ZipFile

import pytest

from documentation.generators import generate_documentation, digest, snapshot_tables
from documentation.extended import CATALOG
from documentation.terminology import Terminology
from documentation.attachment import attach_documentation
from documentation.packages import create_package, inspect_package
from documentation.experiment_packages import create_experiment_package, inspect_experiment_package, import_experiment_package
from documentation.chart import patient_records
from hl7_demo.controlled_reality import generate_fixture
from storage_documentation import validate_baseline, export_documentation, export_attachment


def build(case, profile=None):
    raw = generate_fixture(case)
    baseline, evidence = generate_documentation(raw, version="3", profile=profile or case)
    return raw, baseline, evidence


def mutation(entity, operation, selector, **extra):
    return {"schema_version": 1, "case_id": "test", "default_attachment": "include",
            "operations": [{"entity": entity, "operation": operation, "selector": selector,
                            "expected_matches": 1, **extra}]}


@pytest.mark.parametrize("case,expected", [("R01", ["Z88.0"]), ("R02", ["R11.0"]),
    ("R03", ["Z88.0"]), ("R04", ["Z88.0"]), ("R05", ["Z88.0"]),
    ("R06", ["Z88.0"]), ("R07", []), ("R08", ["Z88.0", "Z88.6"])])
def test_extended_profiles(case, expected):
    raw = generate_fixture(case)
    original = deepcopy(raw)
    baseline, ev = generate_documentation(raw, version="3", profile=case)
    assert baseline["schema_version"] == 2 and ev["generator_version"] == "3"
    assert ev["assertion_profile_sha256"] == digest(ev["assertion_profile"])
    assert [r["condition"]["code"] for r in baseline["recorded_conditions"]] == expected
    assert raw == original
    assert (baseline, ev) == generate_documentation(raw, version="3", profile=case)
    validate_baseline(baseline, ev, raw)
    assert len(snapshot_tables(baseline)) == 7
    assert len(ev["terminology_catalog"]["entries"]) == 17
    assert set(patient_records(baseline, raw["patients"][0]["patient_id"])) == set(snapshot_tables(baseline))


def test_independent_criticality_and_status():
    raw, baseline, ev = build("R08")
    labels = {r["substance"]["code"]: r for r in baseline["recorded_allergies"]}
    assert labels["723"]["criticality"] == "high" and labels["5640"]["criticality"] == "low"
    assert labels["723"]["verification_status"] == "confirmed"
    assert labels["5640"]["verification_status"] == "unconfirmed"
    assert {r["severity"] for r in baseline["recorded_reactions"]} == {"moderate"}
    raw, baseline, _ = build("R06")
    assert baseline["recorded_allergies"][0]["criticality"] == "high"
    assert baseline["recorded_reactions"][0]["severity"] == "severe"
    for status in ("inactive", "resolved"):
        raw, b, _ = build("R01", "R01-" + status)
        assert b["recorded_allergies"][0]["clinical_status"] == status
        assert raw["patient_allergies"][0]["resolved_at"] is None


def test_uncertainty_and_missing_remain_distinct():
    raw, known, _ = build("R01")
    unknown, ev = generate_documentation(raw, version="3", profile="R01-unknown")
    assert known["documentation_run_id"] != unknown["documentation_run_id"]
    assert not unknown["recorded_allergies"][0]["reaction_details"]
    assert "unknown" in unknown["recorded_allergies"][0]["reaction_uncertainty"]
    assert "original reaction is unknown" in unknown["clinical_notes"][0]["text"]
    assert unknown["recorded_reactions"]
    missing, audit = attach_documentation(unknown, mutation("recorded_allergies", "omit_field", {}, field="reaction_uncertainty"))
    assert audit["engine_version"] == "3"
    assert "reaction_uncertainty" not in missing["recorded_allergies"][0]
    assert "original reaction is unknown" not in missing["clinical_notes"][0]["text"]
    assert "reaction history not recorded" in missing["clinical_notes"][0]["text"]


def test_independent_condition_omission_and_packages(tmp_path):
    raw, baseline, ev = build("R04")
    original = deepcopy(baseline)
    condition = baseline["recorded_conditions"][0]
    before = next(n for n in baseline["clinical_notes"] if n["encounter_id"] == raw["encounters"][0]["encounter_id"])
    assert "Z88.0" not in before["text"]
    assert "Z88.0" in next(n["text"] for n in baseline["clinical_notes"] if n["encounter_id"] == condition["encounter_id"])
    variant, audit = attach_documentation(baseline, mutation("recorded_conditions", "omit_record", {}))
    assert variant["recorded_conditions"] == [] and baseline == original
    assert all("Z88.0" not in n["text"] for n in variant["clinical_notes"])
    assert variant["recorded_allergies"] == baseline["recorded_allergies"]
    assert audit["engine_version"] == "3"
    research = create_package(baseline, "Clinical", reality=raw, evidence=ev, reality_name="Reality")
    assert inspect_package(research)[1:] == (baseline, raw, ev)
    with ZipFile(BytesIO(research)) as z:
        assert "tables/recorded_conditions.csv" in z.namelist()
        assert b"criticality" in z.read("tables/recorded_allergies.csv").splitlines()[0]
    assert inspect_package(create_package(baseline, "Clinical"))[1:] == (baseline, None, None)
    experiment = create_experiment_package(variant, "Experiment", baseline=baseline,
        reality=raw, documentation_evidence=ev, mutation_evidence=audit)
    assert inspect_experiment_package(experiment)[1:] == (variant, baseline, raw, ev, audit)
    assert inspect_experiment_package(create_experiment_package(variant, "Experiment"))[1] == variant
    target = tmp_path / "extended.duckdb"
    receipt = import_experiment_package(target, experiment)
    assert export_documentation(receipt["documentation_run_id"], target) == (baseline, ev)
    assert export_attachment(receipt["attachment_run_id"], target) == (variant, audit)
    assert not import_experiment_package(target, experiment)["attachment_imported"]


def test_legacy_shape_and_headers_unchanged():
    raw = generate_fixture("R04")
    baseline, ev = generate_documentation(raw)
    assert baseline["schema_version"] == 1 and ev["generator_version"] == "2"
    assert len(Terminology().entries) == 14 and len(Terminology(CATALOG).entries) == 17
    assert "recorded_conditions" not in baseline
    data = create_package(baseline, "Old", reality=raw, evidence=ev)
    with ZipFile(BytesIO(data)) as z:
        assert "tables/recorded_conditions.csv" not in z.namelist()
        assert b"criticality" not in z.read("tables/recorded_allergies.csv").splitlines()[0]
    assert inspect_package(data)[1:] == (baseline, raw, ev)
    assert generate_documentation(raw) == (baseline, ev)


def test_profile_scope_and_integrity():
    raw, b, ev = build("R04")
    with pytest.raises(ValueError, match="matching"):
        generate_documentation(raw, version="3", profile="R06")
    bad = deepcopy(ev)
    bad["assertion_profile"]["id"] = "altered"
    with pytest.raises(ValueError, match="Assertion profile"):
        validate_baseline(b, bad, raw)
    unconfigured, _ = generate_documentation(raw, version="3")
    assert not unconfigured["recorded_conditions"]
    assert "criticality" not in unconfigured["recorded_allergies"][0]
