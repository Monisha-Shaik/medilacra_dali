import copy
import json
from pathlib import Path

import pytest

from documentation.attachment import attach_documentation, index_records, validate_references
from documentation.cases import mislabeled_reaction_config
from documentation.generators import generate_documentation, TABLES, digest
from documentation.inspect_attachment import main
from hl7_demo.inspect_reality import generate

CONFIG = Path(__file__).resolve().parents[1] / "config/attachment"


@pytest.fixture
def baseline():
    return generate_documentation(generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30"))[0]


def config(name):
    return json.loads((CONFIG / (name + ".json")).read_text())


def rule(entity, selector, operation, **extra):
    return {"schema_version": 1, "case_id": "test", "default_attachment": "include",
            "operations": [{"entity": entity, "selector": selector, "operation": operation, **extra}]}


def test_control_and_repeatability(baseline):
    original = copy.deepcopy(baseline)
    variant, evidence = attach_documentation(baseline, config("control"))
    assert all(variant[t] == baseline[t] for t in TABLES)
    assert evidence["changes"] == evidence["operations"] == []
    assert evidence["attachment_sha256"] == digest(variant)
    assert evidence["documentation_sha256"] == digest(baseline)
    assert (variant, evidence) == attach_documentation(baseline, config("control"))
    assert baseline == original and "configuration" not in variant


@pytest.mark.parametrize("preset", ["missing_reaction", "missing_onset", "missing_verification", "conflicting_code"])
def test_label_field_mutations(baseline, preset):
    original = copy.deepcopy(baseline)
    variant, evidence = attach_documentation(baseline, config(preset))
    target = next(a for a in baseline["recorded_allergies"] if a["substance"]["code"] == "5640")
    changed = next(a for a in variant["recorded_allergies"] if a["documentation_id"] == target["documentation_id"])
    field = {"missing_reaction": "reaction_details", "missing_onset": "onset_at",
             "missing_verification": "verification_status"}.get(preset)
    if field:
        assert field not in changed
    else:
        assert changed["substance"] == {**target["substance"], "code": "723"}
    assert variant["recorded_reactions"] == baseline["recorded_reactions"]
    assert any(x["operation"] == "synchronize_note" for x in evidence["operations"])
    assert any(x["entity"] == "clinical_notes" for x in evidence["changes"])
    assert baseline == original
    assert (variant, evidence) == attach_documentation(baseline, config(preset))


def test_omit_outcomes_does_not_infer_negative(baseline):
    variant, evidence = attach_documentation(baseline, config("missing_outcome"))
    assert len(variant["recorded_outcomes"]) == 6
    assert not any(o["outcome_type"] == "no_reaction" for o in variant["recorded_outcomes"])
    assert len(variant["recorded_administrations"]) == 9
    assert sum(x["entity"] == "recorded_outcomes" and x["after"] is None for x in evidence["changes"]) == 3
    removed = {x["documentation_id"] for x in evidence["changes"] if x["after"] is None}
    for n in variant["clinical_notes"]:
        assert not removed.intersection(id_ for s in n["sections"] for id_ in s["documentation_ids"])
        assert "No reaction reported" not in n["text"]
        assert "explicitly reported no reaction" not in n["text"]


def test_remove_reaction_clears_reference_not_independent_label(baseline):
    label = baseline["recorded_allergies"][0]
    rid = label["reaction_details"][0]["reaction_documentation_id"]
    variant, evidence = attach_documentation(baseline, rule("recorded_reactions", {"documentation_id": rid}, "omit_record"))
    changed = next(a for a in variant["recorded_allergies"] if a["documentation_id"] == label["documentation_id"])
    detail = changed["reaction_details"][0]
    assert detail["reaction_documentation_id"] is None
    assert detail["manifestation"] == label["reaction_details"][0]["manifestation"]
    assert any(o["reaction_documentation_id"] is None and o["outcome_type"] == "allergic_reaction"
               for o in variant["recorded_outcomes"])
    assert any(x["operation"] == "clear_unattached_reference" for x in evidence["operations"])
    validate_references(index_records(variant, "attachment_run_id"))


def test_duplicate_record(baseline):
    variant, evidence = attach_documentation(baseline, config("duplicate_allergy"))
    assert len(variant["recorded_allergies"]) == 4
    added = [x for x in evidence["changes"] if x["before"] is None]
    assert len(added) == 1 and added[0]["entity"] == "recorded_allergies"
    dup = added[0]["after"]
    original = next(a for a in baseline["recorded_allergies"] if a["substance"]["code"] == "5640")
    assert dup == {**original, "documentation_id": dup["documentation_id"]}
    assert dup["documentation_id"] != original["documentation_id"]
    assert any(dup["documentation_id"] in s["documentation_ids"] for n in variant["clinical_notes"] for s in n["sections"])


def test_add_unsupported_allergy(baseline):
    reaction = next(r for r in baseline["recorded_reactions"] if r["classification"] == "nonallergic_reaction")
    coding = {"system": "http://www.nlm.nih.gov/research/umls/rxnorm", "code": "161", "display": "Acetaminophen"}
    cfg = mislabeled_reaction_config(baseline, reaction["documentation_id"], coding)
    variant, evidence = attach_documentation(baseline, cfg)
    added = next(x["after"] for x in evidence["changes"] if x["before"] is None)
    assert added["asserted_type"] == "allergy" and added["substance"] == coding
    assert added["reaction_details"][0]["reaction_documentation_id"] == reaction["documentation_id"]
    assert variant["recorded_reactions"] == baseline["recorded_reactions"]
    assert len(variant["recorded_allergies"]) == 4


def test_explicit_attachment_default_exclude(baseline):
    cfg = rule("recorded_orders", {"documentation_id": baseline["recorded_orders"][0]["documentation_id"]}, "attach")
    cfg["default_attachment"] = "exclude"
    variant, evidence = attach_documentation(baseline, cfg)
    assert sum(len(variant[t]) for t in TABLES) == 1
    assert len(evidence["changes"]) == 44


def test_selector_cardinality_and_protected_fields(baseline):
    with pytest.raises(ValueError, match="expected 1 matches, found 3"):
        attach_documentation(baseline, rule("recorded_allergies", {}, "omit_record"))
    with pytest.raises(ValueError, match="Core identity"):
        attach_documentation(baseline, rule("recorded_allergies", {"substance.code": "5640"}, "omit_field", field="patient_id"))
    with pytest.raises(ValueError, match="expected 1 matches, found 0"):
        attach_documentation(baseline, rule("recorded_allergies", {"substance.code": "unknown"}, "omit_record"))


def test_cli_outputs(baseline, tmp_path):
    raw, out, evidence = (tmp_path / f"{p}.json" for p in ("baseline", "attached", "evidence"))
    raw.write_text(json.dumps(baseline))
    args = [str(raw), str(CONFIG / "missing_outcome.json"), "--out", str(out), "--evidence-out", str(evidence)]
    main(args)
    first = out.read_bytes(), evidence.read_bytes()
    main(args)
    assert first == (out.read_bytes(), evidence.read_bytes())
    assert json.loads(raw.read_text()) == baseline
    with pytest.raises(ValueError, match="distinct"):
        main([str(raw), str(CONFIG / "control.json"), "--out", str(raw), "--evidence-out", str(evidence)])
