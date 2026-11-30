from dataclasses import replace
from datetime import datetime
from random import Random

import pytest

from hl7_demo.generators import gen_patient, gen_encounter
from hl7_demo.allergies import gen_allergies, gen_allergic_reactions
from hl7_demo.medications import gen_medication_orders, gen_medication_administrations
from hl7_demo.medication_reference import load_reactions
from hl7_demo.inspect_reality import generate


def test_allergy_state_and_reaction():
    p = gen_patient()
    p.date_of_birth = "1980-01-01"
    e = replace(gen_encounter(p.patient_id), admit_datetime="2025-01-01 09:00:00",
                discharge_datetime="2025-01-01 12:00:00")
    rng = Random(5)
    assert gen_allergies(p, as_of=e.admit_datetime, allergy_probability=0) == []
    allergies = gen_allergies(p, as_of=e.admit_datetime, rng=rng, allergen_ids=["ALG-001"])
    a = allergies[0]
    assert a.patient_id == p.patient_id
    assert datetime.fromisoformat(p.date_of_birth) <= datetime.fromisoformat(a.onset_at)
    assert a.onset_at <= e.admit_datetime and a.resolved_at is None
    orders = gen_medication_orders(p, e, allergies, rng=rng, count=1,
                                   allergen_order_probability=1)
    admins = gen_medication_administrations(p, e, orders, rng=rng, administration_probability=1)
    assert len(admins) == 1
    assert gen_allergic_reactions(p, admins, allergies, reaction_probability=0) == []
    assert a.resolved_at is None
    reactions = gen_allergic_reactions(p, admins, allergies, rng=rng, reaction_probability=1)
    assert len(reactions) == 1
    r = reactions[0]
    assert r.allergy_id == a.allergy_id and r.patient_id == p.patient_id
    assert r.administration_id == admins[0].administration_id
    assert r.onset_at > admins[0].administered_at
    assert r.reaction_id in load_reactions()
    assert gen_allergic_reactions(p, admins, [], reaction_probability=1) == []
    resolved = replace(a, resolved_at=e.admit_datetime)
    assert gen_allergic_reactions(p, admins, [resolved], reaction_probability=1) == []
    with pytest.raises(ValueError):
        gen_allergies(p, as_of=e.admit_datetime, allergen_ids=["ALG-001", "ALG-001"])


def test_inspection_exercises_all_three_drugs():
    data = generate(3, 43, True)
    for key in ("patients", "encounters", "patient_allergies", "medication_orders",
                "medication_administrations", "allergic_reactions"):
        assert len(data[key]) == 3
    assert {a["medication_id"] for a in data["medication_administrations"]} == {
        "MED-001", "MED-002", "MED-003"}
    assert {r["reaction_id"] for r in data["allergic_reactions"]} == {
        "RXN-001", "RXN-002", "RXN-003"}
    for r in data["allergic_reactions"]:
        assert r["administration_id"] in {a["administration_id"] for a in data["medication_administrations"]}
