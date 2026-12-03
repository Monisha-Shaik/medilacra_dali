"""Resolve only the small local, versioned terminology reference."""
import json
from pathlib import Path

DEFAULT_CATALOG = Path(__file__).resolve().parents[1] / "ref/documentation_terminology.json"
SYSTEMS = {
    "document": "http://loinc.org", "section": "http://loinc.org",
    "ingredient": "http://www.nlm.nih.gov/research/umls/rxnorm",
    "clinical_drug": "http://www.nlm.nih.gov/research/umls/rxnorm",
    "manifestation": "http://snomed.info/sct", "dose_unit": "http://unitsofmeasure.org",
    "condition": "http://hl7.org/fhir/sid/icd-10-cm",
}


class Terminology:
    def __init__(self, path=None):
        self.catalog = json.loads(Path(path or DEFAULT_CATALOG).read_text(encoding="utf-8"))
        if self.catalog["schema_version"] != 1:
            raise ValueError("Unsupported terminology catalog schema")
        self.entries = {}
        for entry in self.catalog["entries"]:
            key = entry["local_id"]
            if key in self.entries or entry["system"] != SYSTEMS.get(entry["role"]):
                raise ValueError(f"Duplicate or invalid terminology binding: {key}")
            if not all(isinstance(entry.get(k), str) and entry[k] for k in ("code", "display", "source")):
                raise ValueError(f"Incomplete terminology binding: {key}")
            self.entries[key] = entry

    def coding(self, key, role):
        entry = self.entries.get(key)
        if entry is None or entry["role"] != role:
            raise ValueError(f"Missing {role} terminology binding: {key}")
        return {k: entry[k] for k in ("system", "code", "display")}

    def validate_reality(self, reality):
        for medication in reality["medications"]:
            self.coding(medication["medication_id"], "clinical_drug")
            self.coding(medication["ingredient_id"], "ingredient")
            self.coding(medication["strength_unit"], "dose_unit")
        for allergen in reality["allergens"]:
            self.coding(allergen["ingredient_id"], "ingredient")
            if self.entries[allergen["ingredient_id"]].get("allergen_id") != allergen["allergen_id"]:
                raise ValueError(f"Allergen binding mismatch: {allergen['allergen_id']}")
        for reaction in reality["reactions"]:
            self.coding(reaction["reaction_id"], "manifestation")
        for table in ("medication_orders", "medication_administrations"):
            for row in reality[table]:
                self.coding(row["dose_unit"], "dose_unit")
        self.coding("progress_note", "document")
        self.coding("medication_history", "section")
        self.coding("allergy_list", "section")
