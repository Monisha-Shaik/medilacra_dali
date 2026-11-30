from dataclasses import replace
from datetime import datetime
from random import Random

import pytest

from hl7_demo.generators import gen_patient, gen_encounter
from hl7_demo.allergies import gen_allergies
from hl7_demo.medications import gen_medication_orders, gen_medication_administrations
from hl7_demo.medication_reference import load_medications, load_allergens


@pytest.fixture
def context():
    p = gen_patient()
    e = replace(gen_encounter(p.patient_id), admit_datetime="2025-01-01 09:00:00",
                discharge_datetime="2025-01-01 12:00:00")
    p.date_of_birth = "1980-01-01"
    return p, e


def test_reference_identity():
    meds, allergens = load_medications(), load_allergens()
    assert len(meds) == len(allergens) == 3
    assert {m["ingredient_id"] for m in meds.values()} == {
        a["ingredient_id"] for a in allergens.values()}


def test_order_and_administration(context):
    p, e = context
    rng = Random(43)
    orders = gen_medication_orders(p, e, [], rng=rng, count=3)
    assert len(orders) == 3
    assert len({o.order_id for o in orders}) == 3
    assert all(o.status == "active" for o in orders)
    admins = gen_medication_administrations(p, e, orders, rng=rng, administration_probability=1)
    assert len(admins) == 3
    lookup = {o.order_id: o for o in orders}
    for a in admins:
        o = lookup[a.order_id]
        assert a.patient_id == o.patient_id == p.patient_id
        assert a.encounter_id == o.encounter_id == e.encounter_id
        assert a.medication_id == o.medication_id
        assert a.dose == o.dose and a.dose_unit == o.dose_unit
        assert datetime.fromisoformat(e.admit_datetime) <= datetime.fromisoformat(o.ordered_at)
        assert o.ordered_at < a.administered_at <= e.discharge_datetime
        assert o.status == "completed"
    assert not gen_medication_administrations(p, e, orders, rng=rng, administration_probability=1)


def test_unadministered_and_no_orders(context):
    p, e = context
    assert gen_medication_orders(p, e, [], count=0) == []
    orders = gen_medication_orders(p, e, [], rng=Random(1), count=1)
    assert gen_medication_administrations(p, e, orders, administration_probability=0) == []
    assert orders[0].status == "active"


def test_allergen_control(context):
    p, e = context
    allergies = gen_allergies(p, as_of=e.admit_datetime, allergen_ids=["ALG-001"])
    normal = gen_medication_orders(p, e, allergies, rng=Random(1), count=20)
    assert len(normal) == 2 and len({o.medication_id for o in normal}) == 2
    assert all(o.medication_id != "MED-001" for o in normal)
    forced = gen_medication_orders(p, e, allergies, rng=Random(1), count=3,
                                   allergen_order_probability=1, allow_repeat_medications=True)
    assert len(forced) == 3 and all(o.medication_id == "MED-001" for o in forced)


def test_wrong_patient_rejected(context):
    p, e = context
    with pytest.raises(ValueError):
        gen_medication_orders(p, replace(e, patient_id="other"), [])
