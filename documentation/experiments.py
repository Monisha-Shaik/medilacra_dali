"""Pure configuration and preview helpers. The attachment engine is the sole executor."""
from copy import deepcopy
import json
from pathlib import Path

from .attachment import attach_documentation, CORE, require
from .generators import TABLES, digest

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config/attachment"
PRESETS = {"Control": "control", "Missing reaction": "missing_reaction",
           "Missing outcome": "missing_outcome", "Missing onset": "missing_onset",
           "Missing verification": "missing_verification", "Duplicate allergy": "duplicate_allergy",
           "Conflicting code": "conflicting_code"}


def preset_config(name):
    if name == "Custom":
        return {"schema_version": 1, "case_id": "custom", "default_attachment": "include", "operations": []}
    return json.loads((CONFIG_DIR / (PRESETS[name] + ".json")).read_text(encoding="utf-8"))


def scalar_fields(rows):
    """Field paths and type-preserving values; omit compound values from selectors."""
    result = {}
    def walk(value, prefix):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from walk(child, prefix + "." + key if prefix else key)
        elif value is None or type(value) in (str, int, float, bool):
            yield prefix, value
    for row in rows:
        for path, value in walk(row, ""):
            values = result.setdefault(path, [])
            if not any(type(v) is type(value) and v == value for v in values):
                values.append(value)
    return dict(sorted(result.items()))


def preview_experiment(baseline, proposed):
    """Calibrate sequential matches, then strictly replay the final configuration.

    The first pass cannot be persisted: generated IDs depend on configuration
    hash. Strict replay guarantees that the approved configuration is executable
    with its final deterministic IDs. Selectors dependent on provisional IDs fail.
    """
    approved = deepcopy(proposed)
    attach_documentation(baseline, approved, _calibrate=True)
    variant, evidence = attach_documentation(baseline, approved)
    matches = [{"step": i + 1, "operation": op["operation"], "entity": op["entity"],
                "matches": 1 if op["operation"] == "add_record" else op["expected_matches"]}
               for i, op in enumerate(approved["operations"])]
    return {"source_sha256": digest(baseline), "proposed_sha256": digest(proposed),
            "configuration": approved, "variant": variant, "evidence": evidence, "matches": matches}


def apply_preview(db, source, proposed, preview):
    """Require current source/configuration and exact replay before persistence."""
    from storage_documentation import export_documentation, persist_attachment
    baseline, _ = export_documentation(source, db)
    require(preview["source_sha256"] == digest(baseline) and
            preview["proposed_sha256"] == digest(proposed), "Preview is stale; preview again")
    cfg = preview["configuration"]
    require(attach_documentation(baseline, cfg) == (preview["variant"], preview["evidence"]),
            "Preview no longer matches execution")
    return persist_attachment(source, cfg, db)


def change_kind(change):
    return "Added" if change["before"] is None else "Removed" if change["after"] is None else "Modified"


def comparison_counts(baseline, evidence):
    counts = {k: 0 for k in ("Added", "Removed", "Modified", "Unchanged")}
    for change in evidence["changes"]:
        counts[change_kind(change)] += 1
    counts["Unchanged"] = sum(len(baseline[t]) for t in TABLES) - counts["Removed"] - counts["Modified"]
    return counts
