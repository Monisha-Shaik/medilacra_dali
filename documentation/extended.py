"""Version 3 documentation assertions over existing v2 clinical projection.

Profiles are explicitly authored research inputs, not clinical inferences.
The old generator and catalog remain unchanged for historical reproduction.
"""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from .generators import generate_documentation, digest, EXTENDED_TABLES, TABLES
from .terminology import Terminology
from .templates import render

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "ref/documentation_terminology_v3.json"
PROFILES = ROOT / "config/scenarios/documentation.json"
EMPTY = {"id": "unconfigured", "fixture": None, "allergies": [], "conditions": []}


def profile_options(reality):
    catalog = json.loads(PROFILES.read_text(encoding="utf-8"))
    if catalog["schema_version"] != 1:
        raise ValueError("Unsupported assertion profile catalog")
    fixture = reality["generation"].get("fixture_id")
    return [p["id"] for p in catalog["profiles"] if fixture and p["fixture"] == fixture] + ["unconfigured"]


def resolve_profile(reality, profile):
    if profile is None or profile == "unconfigured":
        return deepcopy(EMPTY)
    if isinstance(profile, str):
        rows = json.loads(PROFILES.read_text(encoding="utf-8"))["profiles"]
        matches = [p for p in rows if p["id"] == profile]
        if len(matches) != 1:
            raise ValueError("Unknown assertion profile")
        profile = matches[0]
    if not isinstance(profile, dict) or set(profile) != set(EMPTY):
        raise ValueError("Invalid assertion profile")
    profile = deepcopy(profile)
    if not isinstance(profile["id"], str) or not profile["id"]:
        raise ValueError("Invalid profile identity")
    if not isinstance(profile["allergies"], list) or not isinstance(profile["conditions"], list):
        raise ValueError("Invalid profile assertions")
    if profile["fixture"] is None:
        if profile["allergies"] or profile["conditions"]:
            raise ValueError("Unscoped profile cannot assert clinical facts")
    elif profile["fixture"] != reality["generation"].get("fixture_id") or len(reality["patients"]) != 1:
        raise ValueError("Profile requires its matching one-patient reality fixture")
    return profile


def extended_identity(reality_hash, catalog_hash, profile_hash):
    return str(uuid5(NAMESPACE_URL, f"dali-doc:3:{reality_hash}:{catalog_hash}:{profile_hash}"))


def generate_extended(reality, catalog_path=None, *, profile=None):
    profile = resolve_profile(reality, profile)
    term = Terminology(catalog_path or CATALOG)
    for code in ("Z88.0", "Z88.6", "R11.0"):
        term.coding(code, "condition")
    baseline, evidence = generate_documentation(reality, catalog_path or CATALOG)
    profile_hash = digest(profile)
    run = extended_identity(evidence["reality_sha256"], evidence["terminology_sha256"], profile_hash)
    mapping = {r["documentation_id"]: str(uuid5(NAMESPACE_URL, f"{run}:{t}:{r['documentation_id']}"))
               for t in TABLES for r in baseline[t]}
    for t in TABLES:
        for row in baseline[t]:
            row["documentation_id"] = mapping[row["documentation_id"]]
            for field in ("order_documentation_id", "administration_documentation_id", "reaction_documentation_id"):
                if row.get(field) is not None:
                    row[field] = mapping[row[field]]
            for d in row.get("reaction_details", []):
                if d.get("reaction_documentation_id") is not None:
                    d["reaction_documentation_id"] = mapping[d["reaction_documentation_id"]]
            for section in row.get("sections", []):
                section["documentation_ids"] = [mapping[k] for k in section["documentation_ids"]]
    for link in evidence["links"]:
        link["documentation_id"] = mapping[link["documentation_id"]]
    baseline.update(schema_version=2, documentation_run_id=run, recorded_conditions=[])
    evidence.update(documentation_run_id=run, generator_version="3", assertion_profile=profile,
                    assertion_profile_sha256=profile_hash)
    evidence["assumptions"].append("Profile assertions are authored synthetic documentation, not derived clinical truth; condition provenance is encounter context.")
    links = {l["documentation_id"]: l for l in evidence["links"]}
    raw = {a["allergy_id"]: a for a in reality["patient_allergies"]}
    by_allergen = {}
    for row in baseline["recorded_allergies"]:
        sources = links[row["documentation_id"]]["sources"]
        allergy_id = next(s["id"] for s in sources if s["entity"] == "patient_allergies")
        by_allergen.setdefault(raw[allergy_id]["allergen_id"], []).append(row)
    seen = set()
    enums = {"criticality": {"low", "high", "unable-to-assess"},
             "clinical_status": {"active", "inactive", "resolved"},
             "verification_status": {"confirmed", "unconfirmed"},
             "asserted_type": {"allergy", "intolerance"},
             "information_source": {"patient_report", "provider_observation", "historical_documentation", "assumed_history"}}
    for assertion in profile["allergies"]:
        if not isinstance(assertion, dict) or set(assertion) - ({"allergen_id", "reaction_uncertainty"} | enums.keys()):
            raise ValueError("Unexpected allergy assertion field")
        key = assertion["allergen_id"]
        if key in seen or len(by_allergen.get(key, [])) != 1:
            raise ValueError("Allergy profile must select exactly one distinct label")
        seen.add(key)
        row = by_allergen[key][0]
        for field, values in enums.items():
            if field in assertion:
                if assertion[field] not in values:
                    raise ValueError(f"Invalid assertion: {field}")
                row[field] = assertion[field]
        if "reaction_uncertainty" in assertion:
            message = assertion["reaction_uncertainty"]
            if not isinstance(message, str) or not message.strip():
                raise ValueError("Explicit reaction uncertainty requires text")
            row["reaction_uncertainty"] = message
            row["reaction_details"] = []
    encounters = sorted(reality["encounters"], key=lambda e: (e["admit_datetime"], e["encounter_id"]))
    seen = set()
    for assertion in profile["conditions"]:
        if not isinstance(assertion, dict) or set(assertion) != {"visit", "code", "clinical_status", "verification_status", "information_source"}:
            raise ValueError("Invalid condition assertion fields")
        visit = assertion["visit"]
        if type(visit) is not int or not 0 <= visit < len(encounters):
            raise ValueError("Unknown condition encounter")
        key = (visit, assertion["code"])
        if key in seen or assertion["code"] not in {"Z88.0", "Z88.6", "R11.0"}:
            raise ValueError("Duplicate or unsupported condition")
        seen.add(key)
        if assertion["clinical_status"] not in enums["clinical_status"] or assertion["verification_status"] not in enums["verification_status"] or assertion["information_source"] != "provider_documentation":
            raise ValueError("Invalid condition status or source")
        e = encounters[visit]
        did = str(uuid5(NAMESPACE_URL, f"{run}:condition:{visit}:{assertion['code']}"))
        row = {"documentation_id": did, "patient_id": e["patient_id"], "encounter_id": e["encounter_id"],
               "author_id": e["attending_provider_id"], "recorded_at": e["discharge_datetime"],
               "source_system_id": "DALI-SYNTHETIC-CHART",
               "condition": term.coding(assertion["code"], "condition"),
               **{k: assertion[k] for k in ("clinical_status", "verification_status", "information_source")}}
        baseline["recorded_conditions"].append(row)
        evidence["links"].append({"documentation_id": did, "documentation_entity": "recorded_conditions",
                                  "sources": [{"entity": "encounters", "id": e["encounter_id"]}]})
    index = {r["documentation_id"]: (t, r) for t in EXTENDED_TABLES for r in baseline[t]}
    for note in baseline["clinical_notes"]:
        conditions = [r["documentation_id"] for r in baseline["recorded_conditions"]
                      if r["encounter_id"] == note["encounter_id"]
                      and datetime.fromisoformat(r["recorded_at"]) <= datetime.fromisoformat(note["recorded_at"])]
        note["sections"].append({"title": "Recorded conditions", "documentation_ids": conditions})
        groups = {t: [] for t in EXTENDED_TABLES if t != "clinical_notes"}
        for section in note["sections"]:
            for key in section["documentation_ids"]:
                t, row = index[key]
                groups[t].append(row)
        note["text"] = render(groups)
    evidence["documentation_sha256"] = digest(baseline)
    return baseline, evidence
