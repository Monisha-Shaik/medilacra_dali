"""Build a deterministic complete-information control from validated raw reality."""
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

from storage_dali import canonical_json, validate_snapshot
from .models import (RecordedAllergy, RecordedOrder, RecordedAdministration,
                     RecordedReaction, RecordedOutcome, ClinicalNote)
from .terminology import Terminology
from .templates import render_note

GENERATOR_VERSION = "2"
SOURCE_SYSTEM = "DALI-SYNTHETIC-CHART"
TABLES = ("recorded_allergies", "recorded_orders", "recorded_administrations",
          "recorded_reactions", "recorded_outcomes", "clinical_notes")


EXTENDED_TABLES = TABLES + ("recorded_conditions",)
SUPPORTED_GENERATOR_VERSIONS = ("2", "3")


def snapshot_tables(snapshot):
    version = snapshot.get("schema_version")
    if type(version) is not int or version not in (1, 2):
        raise ValueError("Unsupported clinical snapshot schema")
    return TABLES if version == 1 else EXTENDED_TABLES


def digest(value):
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


def ordered(rows, key):
    return sorted(rows, key=lambda row: row[key])


def latest(*times):
    return max((t for t in times if t is not None), key=datetime.fromisoformat)


def generate_documentation(reality, catalog_path=None, *, version=None, profile=None):
    """Return (clinical baseline, private evaluation manifest). Never mutate source."""
    if version == "3":
        from .extended import generate_extended
        return generate_extended(reality, catalog_path, profile=profile)
    if version not in (None, "2") or profile is not None:
        raise ValueError("Unsupported documentation version or profile")
    validate_snapshot(reality)
    term = Terminology(catalog_path)
    term.validate_reality(reality)
    source_hash, catalog_hash = digest(reality), digest(term.catalog)
    run = str(uuid5(NAMESPACE_URL, f"dali-doc:{GENERATOR_VERSION}:{source_hash}:{catalog_hash}"))
    baseline = {"schema_version": 1, "documentation_run_id": run,
                **{table: [] for table in TABLES}}
    evidence = {"schema_version": 1, "documentation_run_id": run,
                "reality_run_id": reality["generation"].get("run_id") or "sha256:" + source_hash,
                "reality_sha256": source_hash, "terminology_sha256": catalog_hash,
                "terminology_catalog": term.catalog, "generator_version": GENERATOR_VERSION,
                "assumptions": [
                    "Complete-information synthetic control, not clinical verification.",
                    "Allergy history is assumed available at first encounter or later onset; label recorded as a single latest summary.",
                    "Provider observations and patient follow-up reports are simulated; no actual observer is inferred from raw reality.",
                    "Outcome known only at end of observation interval or later reaction resolution.",
                    "No automatic delabeling after uneventful exposure."
                ], "links": []}
    encounters = {e["encounter_id"]: e for e in reality["encounters"]}
    admins = {a["administration_id"]: a for a in reality["medication_administrations"]}
    allergies = {a["allergy_id"]: a for a in reality["patient_allergies"]}
    allergens = {a["allergen_id"]: a for a in reality["allergens"]}
    raw_reactions = {r["reaction_event_id"]: r for r in reality["allergic_reactions"]}
    orders_admin = {a["order_id"]: a for a in admins.values() if a["order_id"]}
    by_patient = defaultdict(list)
    for e in encounters.values():
        by_patient[e["patient_id"]].append(e)
    for rows in by_patient.values():
        rows.sort(key=lambda e: (datetime.fromisoformat(e["admit_datetime"]), e["encounter_id"]))
    record_ids = {}
    by_encounter = defaultdict(lambda: defaultdict(list))
    labels_by_patient = defaultdict(list)
    allergy_reactions = defaultdict(list)

    def identity(table, key):
        return str(uuid5(NAMESPACE_URL, f"{run}:{table}:{key}"))

    def common(table, key, patient, encounter, author, recorded_at):
        return dict(documentation_id=identity(table, key), patient_id=patient,
                    encounter_id=encounter, author_id=author, recorded_at=recorded_at,
                    source_system_id=SOURCE_SYSTEM)

    def source(table, key):
        return {"entity": table, "id": key}

    def add(table, key, obj, sources, *, origin_encounter=None):
        row = asdict(obj)
        baseline[table].append(row)
        record_ids[table, key] = row["documentation_id"]
        evidence["links"].append({"documentation_id": row["documentation_id"],
                                  "documentation_entity": table, "sources": sources})
        encounter = origin_encounter or row["encounter_id"]
        if encounter is not None:
            by_encounter[encounter][table].append(row)
        return row

    for o in ordered(reality["medication_orders"], "order_id"):
        key = o["order_id"]
        e = encounters[o["encounter_id"]]
        # Completed status is not available at prescribing time.
        recorded = (orders_admin[key]["administered_at"] if o["status"] == "completed"
                    else e["discharge_datetime"] if o["status"] == "cancelled" else o["ordered_at"])
        add("recorded_orders", key, RecordedOrder(
            **common("recorded_orders", key, o["patient_id"], o["encounter_id"], o["ordering_provider_id"], recorded),
            medication=term.coding(o["medication_id"], "clinical_drug"),
            dose=o["dose"], dose_unit=term.coding(o["dose_unit"], "dose_unit"),
            route=o["route"], ordered_at=o["ordered_at"], status=o["status"]),
            [source("medication_orders", key)])
    for a in ordered(reality["medication_administrations"], "administration_id"):
        key = a["administration_id"]
        e = encounters[a["encounter_id"]]
        actor = a["administering_provider_id"] or a["patient_id"]
        add("recorded_administrations", key, RecordedAdministration(
            **common("recorded_administrations", key, a["patient_id"], a["encounter_id"],
                     e["attending_provider_id"], a["administered_at"]),
            medication=term.coding(a["medication_id"], "clinical_drug"),
            dose=a["dose"], dose_unit=term.coding(a["dose_unit"], "dose_unit"), route=a["route"],
            administered_at=a["administered_at"], administering_actor_type=a["administration_actor_type"],
            administering_actor_id=actor,
            order_documentation_id=record_ids["recorded_orders", a["order_id"]] if a["order_id"] else None),
            [source("medication_administrations", key)])
    for o in ordered(reality["medication_outcomes"], "outcome_id"):
        key = o["outcome_id"]
        a = admins[o["administration_id"]]
        e = encounters[a["encounter_id"]]
        provider = e["attending_provider_id"]
        reaction = None
        if o["outcome_type"] != "no_reaction":
            if o["outcome_type"] == "allergic_reaction":
                raw = raw_reactions[o["allergic_reaction_event_id"]]
                onset, resolved, severity, manifestation = (raw[k] for k in ("onset_at", "resolved_at", "severity", "reaction_id"))
                reaction_source = source("allergic_reactions", raw["reaction_event_id"])
            else:
                onset, resolved, severity, manifestation = (o[k] for k in ("nonallergic_onset_at", "nonallergic_resolved_at", "nonallergic_severity", "nonallergic_reaction_id"))
                reaction_source = source("medication_outcomes", key)
            inside = datetime.fromisoformat(onset) <= datetime.fromisoformat(e["discharge_datetime"])
            observed = (inside and resolved is not None and
                        datetime.fromisoformat(resolved) <= datetime.fromisoformat(e["discharge_datetime"])
                        and a["administration_actor_type"] == "provider")
            reaction = add("recorded_reactions", key, RecordedReaction(
                **common("recorded_reactions", key, a["patient_id"], e["encounter_id"] if inside else None,
                         provider, latest(onset, resolved)),
                medication=term.coding(a["medication_id"], "clinical_drug"),
                manifestation=term.coding(manifestation, "manifestation"),
                classification=o["outcome_type"], onset_at=onset, resolved_at=resolved, severity=severity,
                information_source="provider_observation" if observed else "patient_report",
                reporter_id=provider if observed else a["patient_id"],
                administration_documentation_id=record_ids["recorded_administrations", a["administration_id"]]),
                [reaction_source, source("medication_administrations", a["administration_id"])],
                origin_encounter=e["encounter_id"])
            if o["outcome_type"] == "allergic_reaction":
                allergy_reactions[raw["allergy_id"]].append(reaction)
        recorded = latest(o["observation_end_at"], reaction["recorded_at"] if reaction else None)
        observed = (datetime.fromisoformat(recorded) <= datetime.fromisoformat(e["discharge_datetime"])
                    and a["administration_actor_type"] == "provider")
        add("recorded_outcomes", key, RecordedOutcome(
            **common("recorded_outcomes", key, a["patient_id"], e["encounter_id"], provider, recorded),
            administration_documentation_id=record_ids["recorded_administrations", a["administration_id"]],
            observation_start_at=o["observation_start_at"], observation_end_at=o["observation_end_at"],
            outcome_type=o["outcome_type"], reaction_documentation_id=reaction["documentation_id"] if reaction else None,
            information_source="provider_observation" if observed else "patient_report",
            reporter_id=provider if observed else a["patient_id"]),
            [source("medication_outcomes", key)])
    for key, allergy in sorted(allergies.items()):
        first = by_patient[allergy["patient_id"]][0]
        linked = sorted(allergy_reactions[key], key=lambda r: (datetime.fromisoformat(r["onset_at"]), r["documentation_id"]))
        recorded = latest(first["admit_datetime"], allergy["onset_at"], allergy["resolved_at"],
                          *(r["recorded_at"] for r in linked))
        label = add("recorded_allergies", key, RecordedAllergy(
            **common("recorded_allergies", key, allergy["patient_id"], None,
                     first["attending_provider_id"], recorded),
            substance=term.coding(allergens[allergy["allergen_id"]]["ingredient_id"], "ingredient"),
            asserted_type="allergy", clinical_status="resolved" if allergy["resolved_at"] else "active",
            verification_status="unconfirmed", onset_at=allergy["onset_at"], resolved_at=allergy["resolved_at"],
            reaction_details=[{"reaction_documentation_id": r["documentation_id"],
                               "manifestation": r["manifestation"], "severity": r["severity"]} for r in linked],
            information_source="assumed_history"),
            [source("patient_allergies", key)] +
            [source("allergic_reactions", r["reaction_event_id"]) for r in raw_reactions.values() if r["allergy_id"] == key])
        labels_by_patient[allergy["patient_id"]].append(label)
    for e in ordered(reality["encounters"], "encounter_id"):
        key = e["encounter_id"]
        rows = by_encounter[key]
        orders, administrations, reactions, outcomes = (rows[t] for t in
            ("recorded_orders", "recorded_administrations", "recorded_reactions", "recorded_outcomes"))
        recorded = latest(e["discharge_datetime"], *(r["recorded_at"] for group in
                          (orders, administrations, reactions, outcomes) for r in group))
        labels = [a for a in labels_by_patient[e["patient_id"]]
                  if datetime.fromisoformat(a["recorded_at"]) <= datetime.fromisoformat(recorded)]
        def section(code, groups):
            return {"coding": term.coding(code, "section"),
                    "documentation_ids": [r["documentation_id"] for group in groups for r in group]}
        add("clinical_notes", key, ClinicalNote(
            **common("clinical_notes", key, e["patient_id"], key, e["attending_provider_id"], recorded),
            document_type=term.coding("progress_note", "document"), author_role="attending_provider",
            sections=[section("medication_history", (orders, administrations, outcomes)),
                      section("allergy_list", (reactions, labels))],
            text=render_note(orders, administrations, reactions, outcomes, labels)),
            [source("encounters", key)])
    evidence["documentation_sha256"] = digest(baseline)
    return baseline, evidence
