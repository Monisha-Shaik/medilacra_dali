"""Simple narratives derived only from baseline documentation records."""
def medication_text(row):
    return f"{row['medication']['display']}; dose {row['dose']:g} {row['dose_unit']['code']}, route {row['route']}"


def render_note(orders, administrations, reactions, outcomes, allergies):
    lines = []
    for o in orders:
        lines.append(f"Ordered {medication_text(o)} at {o['ordered_at']}. Recorded order status: {o['status']}.")
    for a in administrations:
        lines.append(f"Administered {medication_text(a)} at {a['administered_at']} (actor: {a['administering_actor_type']}).")
    if not lines:
        lines.append("No medication orders or administrations in this encounter's baseline documentation.")
    for o in outcomes:
        if o["outcome_type"] == "no_reaction":
            lines.append(f"No reaction reported during {o['observation_start_at']} to {o['observation_end_at']}.")
        else:
            lines.append(f"Recorded outcome: {o['outcome_type'].replace('_', ' ')} during "
                         f"{o['observation_start_at']} to {o['observation_end_at']}.")
    adverse = []
    for r in reactions:
        adverse.append(f"{r['manifestation']['display']} following {r['medication']['display']}; "
                       f"onset {r['onset_at']}; severity {r['severity']}; "
                       f"resolution {r['resolved_at'] or 'not recorded'}; "
                       f"classification {r['classification']}; source {r['information_source'].replace('_', ' ')}.")
    for a in allergies:
        details = "; ".join(f"{d['manifestation']['display']} ({d['severity']})" for d in a["reaction_details"])
        adverse.append(f"{a['substance']['display']} — {a['asserted_type']}, {a['clinical_status']}, "
                       f"verification {a['verification_status']}; reported onset {a['onset_at']}; "
                       f"reaction history: {details or 'not recorded'}.")
    if not adverse:
        adverse.append("No allergy or adverse reaction records available in this note's baseline.")
    return "\n".join(["Medication history", *lines, "", "Allergies and adverse reactions", *adverse])
