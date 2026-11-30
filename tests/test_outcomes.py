from dataclasses import replace
from datetime import datetime
from random import Random

import pytest

from hl7_demo.generators import gen_patient, gen_encounter
from hl7_demo.allergies import gen_allergies, gen_allergic_reactions
from hl7_demo.medications import gen_medication_orders, gen_medication_administrations
from hl7_demo.outcomes import gen_medication_outcomes


def test_outcomes_and_actors():
    p = gen_patient()
    e = gen_encounter(p.patient_id)
    rng = Random(43)
    allergies = gen_allergies(p, as_of=e.admit_datetime, rng=rng, allergen_ids=["ALG-001"])
    orders = gen_medication_orders(p, e, allergies, count=1, rng=rng, allergen_order_probability=1)
    admins = gen_medication_administrations(p, e, orders, rng=rng,
                                            administration_probability=1, self_administration_probability=1)
    a = admins[0]
    assert a.administration_actor_type == "patient" and a.administering_provider_id is None
    rs = gen_allergic_reactions(p, admins, allergies, rng=rng, reaction_probability=1, encounter=e)
    assert len(rs) == 1 and rs[0].resolved_at > rs[0].onset_at
    assert allergies[0].resolved_at is None
    o = gen_medication_outcomes(p, admins, rs, rng=rng, nonallergic_probability=1)[0]
    assert o.outcome_type == "allergic_reaction" and o.allergic_reaction_event_id == rs[0].reaction_event_id
    assert o.nonallergic_reaction_id is None
    o = gen_medication_outcomes(p, admins, [], rng=rng, nonallergic_probability=1)[0]
    assert o.outcome_type == "nonallergic_reaction" and o.nonallergic_reaction_id == "RXN-004"
    assert a.administered_at < o.nonallergic_onset_at < o.nonallergic_resolved_at
    o = gen_medication_outcomes(p, admins, [], rng=rng, nonallergic_probability=0)[0]
    assert o.outcome_type == "no_reaction" and o.allergic_reaction_event_id is None
    assert (datetime.fromisoformat(o.observation_end_at) - datetime.fromisoformat(a.administered_at)).total_seconds() == 86400
    with pytest.raises(ValueError):
        gen_medication_outcomes(p, [], rs)
    with pytest.raises(ValueError):
        gen_medication_outcomes(p, [replace(a, patient_id="other")], [])
    with pytest.raises(ValueError):
        gen_allergic_reactions(p, admins, allergies, reaction_probability=1, reaction_id="RXN-004")


def test_provider_actor():
    p = gen_patient()
    e = gen_encounter(p.patient_id)
    orders = gen_medication_orders(p, e, [], count=1)
    a = gen_medication_administrations(p, e, orders, administration_probability=1,
                                       self_administration_probability=0)[0]
    assert a.administration_actor_type == "provider"
    assert a.administering_provider_id == e.attending_provider_id
