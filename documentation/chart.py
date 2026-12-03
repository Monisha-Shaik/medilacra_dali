"""Clinical-only read model, reusable for baseline and attached charts.

No truth links, raw exposures, susceptibilities, or evidence enter this module.
Optional display context is limited to patient/encounter identity metadata.
"""
from collections import Counter, defaultdict


LABELS = {
    "recorded_allergies": "Allergy labels", "recorded_orders": "Medication orders",
    "recorded_administrations": "Medication administrations", "recorded_reactions": "Reactions",
    "recorded_outcomes": "Exposure outcomes", "clinical_notes": "Clinical notes",
    "recorded_conditions": "Recorded conditions",
}


def display(row, key):
    value = row.get(key)
    return "Not recorded" if value is None or value == "" else str(value)


def coding(row, key):
    value = row.get(key)
    if not isinstance(value, dict):
        return "Not recorded"
    return f"{display(value, 'display')} [{display(value, 'code')}]"


def identity_context(reality):
    return {
        "patients": {r["patient_id"]: {k: r[k] for k in
            ("patient_name", "date_of_birth", "sex", "gender")} for r in reality["patients"]},
        "encounters": {r["encounter_id"]: {k: r[k] for k in
            ("patient_id", "admit_datetime", "discharge_datetime", "patient_class")}
            for r in reality["encounters"]},
    }


def patient_records(snapshot, patient):
    return {t: [r for r in snapshot[t] if r["patient_id"] == patient] for t in LABELS if t in snapshot}


def chart_history(snapshot, patient):
    rows = patient_records(snapshot, patient)
    admins = {r["documentation_id"]: r for r in rows["recorded_administrations"]}
    encounters = defaultdict(lambda: defaultdict(list))
    order_counts, admin_counts = Counter(), Counter()
    for t, records in rows.items():
        if t == "recorded_allergies":
            continue
        for row in records:
            visit = row.get("encounter_id")
            # Group follow-up by the recorded originating exposure, without changing
            # the record's actual encounter association or time.
            if t in ("recorded_reactions", "recorded_outcomes"):
                exposure = admins.get(row.get("administration_documentation_id"))
                if exposure is not None:
                    visit = exposure.get("encounter_id") or visit
            encounters[visit][t].append(row)
            if t == "recorded_orders":
                order_counts[coding(row, "medication")] += 1
            if t == "recorded_administrations":
                admin_counts[coding(row, "medication")] += 1
    summary = [{"Medication": m, "Orders": order_counts[m], "Administrations": admin_counts[m]}
               for m in sorted(order_counts.keys() | admin_counts.keys())]
    return rows["recorded_allergies"], summary, dict(encounters), admins
