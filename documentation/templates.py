"""Canonical v2 clinical note renderer; only available structured assertions."""
def value(row, key):
    v = row.get(key)
    return "not recorded" if v is None or v == "" else (f"{v:g}" if isinstance(v, float) else str(v))


def coding(row, key):
    v = row.get(key)
    if not isinstance(v, dict):
        return "not recorded"
    return f"{value(v, 'display')} [code: {value(v, 'code')}]"


def render(groups):
    med, adverse = [], []
    admins = {a["documentation_id"]: a for a in groups["recorded_administrations"]}
    for o in groups["recorded_orders"]:
        med.append(f"Order: {coding(o, 'medication')}; dose {value(o, 'dose')} "
                   f"{coding(o, 'dose_unit')}; route {value(o, 'route')}; "
                   f"ordered {value(o, 'ordered_at')}; status {value(o, 'status')}.")
    for a in groups["recorded_administrations"]:
        med.append(f"Administration: {coding(a, 'medication')}; dose {value(a, 'dose')} "
                   f"{coding(a, 'dose_unit')}; route {value(a, 'route')}; "
                   f"time {value(a, 'administered_at')}; actor {value(a, 'administering_actor_type')}.")
    for o in groups["recorded_outcomes"]:
        outcome = value(o, "outcome_type")
        if outcome == "no_reaction":
            outcome = "explicitly reported no reaction" if o.get("information_source") == "patient_report" else "documented no reaction"
        medication = coding(admins.get(o.get("administration_documentation_id"), {}), "medication")
        med.append(f"Exposure outcome: {medication}; {outcome}; interval {value(o, 'observation_start_at')} "
                   f"to {value(o, 'observation_end_at')}; source {value(o, 'information_source')}.")
    for r in groups["recorded_reactions"]:
        adverse.append(f"Reaction: {coding(r, 'manifestation')} following {coding(r, 'medication')}; "
                       f"onset {value(r, 'onset_at')}; resolution {value(r, 'resolved_at')}; "
                       f"severity {value(r, 'severity')}; classification {value(r, 'classification')}; "
                       f"source {value(r, 'information_source')}.")
    for a in groups["recorded_allergies"]:
        details = "; ".join(f"{coding(d, 'manifestation')} ({value(d, 'severity')})"
                            for d in (a.get("reaction_details") or []) if isinstance(d, dict))
        if "recorded_conditions" in groups:
            if a.get("reaction_uncertainty"):
                details = "; ".join(x for x in (details, str(a["reaction_uncertainty"])) if x)
            criticality = f"; criticality {value(a, 'criticality')}"
        else:
            criticality = ""
        adverse.append(f"Label: {coding(a, 'substance')}; type {value(a, 'asserted_type')}; "
                       f"status {value(a, 'clinical_status')}; verification {value(a, 'verification_status')}{criticality}; "
                       f"onset {value(a, 'onset_at')}; resolution {value(a, 'resolved_at')}; "
                       f"reaction history {details or 'not recorded'}.")
    lines = ["Medication history", *(med or ["No medication orders or administrations available in this note."]),
             "", "Allergies and adverse reactions",
             *(adverse or ["No allergy or adverse reaction documentation available in this note."])]
    if "recorded_conditions" in groups:
        conditions = [f"Condition: {coding(c, 'condition')}; status {value(c, 'clinical_status')}; "
                      f"verification {value(c, 'verification_status')}; source {value(c, 'information_source')}."
                      for c in groups["recorded_conditions"]]
        lines.extend(["", "Recorded conditions", *(conditions or ["No condition assertions available in this note."])])
    return "\n".join(lines)


def render_note(orders, administrations, reactions, outcomes, allergies):
    return render({"recorded_orders": orders, "recorded_administrations": administrations,
                   "recorded_reactions": reactions, "recorded_outcomes": outcomes,
                   "recorded_allergies": allergies})
