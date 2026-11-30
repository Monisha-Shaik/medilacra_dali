import copy
import json
from collections import Counter
from datetime import datetime

import pytest

from documentation.generators import generate_documentation, digest, TABLES
from documentation.terminology import Terminology
from documentation.inspect_documentation import main
from hl7_demo.inspect_reality import generate


@pytest.fixture
def reality():
    return generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30")


def test_minimum_catalog_and_binding(reality):
    term = Terminology()
    assert len(term.entries) == 14
    term.validate_reality(reality)
    assert term.coding("ING-002", "ingredient")["code"] == "5640"
    assert term.coding("MED-002", "clinical_drug")["code"] == "310965"
    assert term.coding("RXN-004", "manifestation")["code"] == "422587007"
    with pytest.raises(ValueError, match="Missing"):
        term.coding("MED-002", "ingredient")


def test_missing_mapping_fails(reality, tmp_path):
    catalog = Terminology().catalog
    catalog["entries"] = [e for e in catalog["entries"] if e["local_id"] != "RXN-004"]
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog))
    with pytest.raises(ValueError, match="RXN-004"):
        generate_documentation(reality, path)


def test_deterministic_complete_baseline(reality):
    original = copy.deepcopy(reality)
    baseline, evidence = generate_documentation(reality)
    assert (baseline, evidence) == generate_documentation(reality)
    assert reality == original
    assert {k: len(baseline[k]) for k in TABLES} == dict(
        recorded_allergies=3, recorded_orders=9, recorded_administrations=9,
        recorded_reactions=6, recorded_outcomes=9, clinical_notes=9)
    assert evidence["reality_sha256"] == digest(reality)
    assert evidence["documentation_sha256"] == digest(baseline)
    ids = {r["documentation_id"] for t in TABLES for r in baseline[t]}
    assert len(ids) == sum(len(baseline[t]) for t in TABLES)
    assert ids == {r["documentation_id"] for r in evidence["links"]}
    assert "reality_sha256" not in baseline
    assert "links" not in baseline
    assert Counter(o["outcome_type"] for o in baseline["recorded_outcomes"]) == {
        "allergic_reaction": 3, "nonallergic_reaction": 3, "no_reaction": 3}
    assert {r["substance"]["code"] for r in baseline["recorded_allergies"]} == {"723", "5640", "161"}
    assert {r["clinical_status"] for r in baseline["recorded_allergies"]} == {"active"}
    assert all(r["verification_status"] == "unconfirmed" for r in baseline["recorded_allergies"])


def test_links_and_note_chronology(reality):
    baseline, evidence = generate_documentation(reality)
    index = {r["documentation_id"]: r for t in TABLES for r in baseline[t]}
    for a in baseline["recorded_administrations"]:
        assert index[a["order_documentation_id"]]["patient_id"] == a["patient_id"]
    for o in baseline["recorded_outcomes"]:
        assert datetime.fromisoformat(o["recorded_at"]) >= datetime.fromisoformat(o["observation_end_at"])
        assert index[o["administration_documentation_id"]]["patient_id"] == o["patient_id"]
        if o["reaction_documentation_id"]:
            r = index[o["reaction_documentation_id"]]
            assert r["administration_documentation_id"] == o["administration_documentation_id"]
            assert r["patient_id"] == o["patient_id"]
        else:
            assert o["outcome_type"] == "no_reaction"
    for note in baseline["clinical_notes"]:
        assert note["document_type"]["code"] == "11506-3"
        for section in note["sections"]:
            for id_ in section["documentation_ids"]:
                row = index[id_]
                assert row["patient_id"] == note["patient_id"]
                assert datetime.fromisoformat(row["recorded_at"]) <= datetime.fromisoformat(note["recorded_at"])
    # All raw post-discharge allergic reactions remain outside encounter attribution,
    # but their documentation is reachable from the originating encounter note.
    raw = {r["reaction_event_id"]: r for r in reality["allergic_reactions"]}
    for link in evidence["links"]:
        if link["documentation_entity"] != "recorded_reactions":
            continue
        for src in link["sources"]:
            if src["entity"] == "allergic_reactions" and raw[src["id"]]["encounter_id"] is None:
                r = index[link["documentation_id"]]
                assert r["encounter_id"] is None
                assert r["information_source"] == "patient_report"
                assert any(r["documentation_id"] in s["documentation_ids"]
                           for n in baseline["clinical_notes"] for s in n["sections"])


def test_empty_exposures(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text('{"orders_per_encounter":[0,0],"allergy_probability":0}')
    baseline, evidence = generate_documentation(generate(2, 43, False, encounters_per_patient=2,
                                                         as_of="2026-11-30", config_path=cfg))
    assert len(baseline["clinical_notes"]) == 4
    assert not any(baseline[t] for t in TABLES if t != "clinical_notes")
    assert all("No medication orders or administrations" in n["text"] for n in baseline["clinical_notes"])


def test_cli_separation_and_repeatability(reality, tmp_path):
    raw, out, evidence = (tmp_path / name for name in ("raw.json", "doc.json", "evidence.json"))
    raw.write_text(json.dumps(reality))
    before = raw.read_bytes()
    args = [str(raw), "--out", str(out), "--evidence-out", str(evidence)]
    main(args)
    snapshot = (out.read_bytes(), evidence.read_bytes())
    main(args)
    assert snapshot == (out.read_bytes(), evidence.read_bytes())
    assert raw.read_bytes() == before
    assert json.loads(evidence.read_text())["documentation_sha256"] == digest(json.loads(out.read_text()))
    with pytest.raises(SystemExit):
        main([str(raw), "--out", str(raw), "--evidence-out", str(evidence)])
