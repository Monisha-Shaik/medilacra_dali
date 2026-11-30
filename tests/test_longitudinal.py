from collections import Counter
from datetime import datetime
from random import Random

import pytest

from hl7_demo.generators import gen_patient
from hl7_demo.inspect_reality import generate
from hl7_demo.longitudinal import gen_encounter_history
from hl7_demo.reality_config import load_dali_profile, load_generation_config


def dt(value):
    return datetime.fromisoformat(value)


def test_longitudinal_exercise():
    data = generate(3, 43, True, encounters_per_patient=3, as_of="2026-11-30")
    assert len(data["patients"]) == 3
    assert len(data["patient_allergies"]) == 3
    assert len(data["encounters"]) == len(data["medication_orders"]) == 9
    assert len(data["medication_administrations"]) == len(data["medication_outcomes"]) == 9
    assert len(data["allergic_reactions"]) == 3
    assert Counter(o["outcome_type"] for o in data["medication_outcomes"]) == {
        "allergic_reaction": 3, "nonallergic_reaction": 3, "no_reaction": 3}
    admins = {a["administration_id"]: a for a in data["medication_administrations"]}
    orders = {o["order_id"]: o for o in data["medication_orders"]}
    outcomes = {o["administration_id"]: o for o in data["medication_outcomes"]}
    allergies = {a["patient_id"]: a for a in data["patient_allergies"]}
    medications = {m["medication_id"]: m["ingredient_id"] for m in data["medications"]}
    allergens = {a["allergen_id"]: a["ingredient_id"] for a in data["allergens"]}
    reactions = {r["reaction_event_id"]: r for r in data["allergic_reactions"]}
    for p in data["patients"]:
        pid = p["patient_id"]
        encounters = [e for e in data["encounters"] if e["patient_id"] == pid]
        assert len(encounters) == 3
        assert dt(allergies[pid]["onset_at"]) <= dt(encounters[0]["admit_datetime"])
        assert all(dt(p["date_of_birth"]) < dt(e["admit_datetime"]) for e in encounters)
        for left, right in zip(encounters, encounters[1:]):
            assert dt(left["discharge_datetime"]) < dt(right["admit_datetime"])
        assert allergies[pid]["resolved_at"] is None
        for i, e in enumerate(encounters):
            a = next(a for a in admins.values() if a["encounter_id"] == e["encounter_id"])
            o = outcomes[a["administration_id"]]
            order = orders[a["order_id"]]
            assert order["patient_id"] == a["patient_id"] == o["patient_id"] == pid
            assert dt(e["admit_datetime"]) <= dt(order["ordered_at"]) < dt(a["administered_at"])
            assert dt(a["administered_at"]) <= dt(e["discharge_datetime"])
            assert o["observation_start_at"] == a["administered_at"]
            assert dt(o["observation_end_at"]) <= dt(data["generation"]["as_of"])
            assert (medications[a["medication_id"]] == allergens[allergies[pid]["allergen_id"]]) == (i != 1)
            if i == 0:
                r = reactions[o["allergic_reaction_event_id"]]
                assert r["allergy_id"] == allergies[pid]["allergy_id"]
                assert dt(a["administered_at"]) < dt(r["onset_at"]) < dt(r["resolved_at"])
                assert r["administration_id"] == a["administration_id"]
                assert o["nonallergic_reaction_id"] is None
            elif i == 1:
                assert o["nonallergic_reaction_id"] == "RXN-004"
                assert dt(a["administered_at"]) < dt(o["nonallergic_onset_at"]) < dt(o["nonallergic_resolved_at"])
                assert o["allergic_reaction_event_id"] is None
            else:
                assert o["outcome_type"] == "no_reaction"
                assert o["allergic_reaction_event_id"] is None and o["nonallergic_reaction_id"] is None


def test_ordinary_history_has_unique_products_and_outcomes():
    data = generate(10, 43, False, encounters_per_patient=3, as_of="2026-11-30")
    assert len(data["encounters"]) == 30
    assert {e["hospital_service"] for e in data["encounters"]} <= {"MED", "ER"}
    keys = [(o["encounter_id"], o["medication_id"]) for o in data["medication_orders"]]
    assert len(keys) == len(set(keys))
    assert {a["administration_id"] for a in data["medication_administrations"]} == {
        o["administration_id"] for o in data["medication_outcomes"]}
    assert len(data["medication_administrations"]) == len(data["medication_outcomes"])
    assert not data["allergic_reactions"]
    enc = {e["encounter_id"]: e for e in data["encounters"]}
    for a in data["medication_administrations"]:
        if a["administration_actor_type"] == "patient":
            assert a["administering_provider_id"] is None
        else:
            assert a["administration_actor_type"] == "provider"
            assert a["administering_provider_id"] == enc[a["encounter_id"]]["attending_provider_id"]


def test_config_validation(tmp_path):
    config = tmp_path / "config.json"
    config.write_text('{"encounters_per_patient": 4, "nonallergic_probability": 1}')
    assert load_generation_config(config)["encounters_per_patient"] == 4
    assert load_generation_config(config, {"encounters_per_patient": 2})["encounters_per_patient"] == 2
    with pytest.raises(ValueError):
        load_generation_config(overrides={"reaction_probability": 2})
    with pytest.raises(ValueError):
        load_generation_config(overrides={"resolution_minutes": [240, 30]})
    with pytest.raises(ValueError):
        load_generation_config(overrides={"unknown": True})


def test_short_history_is_rejected():
    p = gen_patient()
    with pytest.raises(ValueError):
        gen_encounter_history(p, count=3, history_days=1,
                              as_of=dt("2026-11-30"), observation_hours=24,
                              max_resolution_minutes=240, profile=load_dali_profile(), rng=Random(43))
