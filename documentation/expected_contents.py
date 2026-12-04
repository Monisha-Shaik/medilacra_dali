"""Bounded research-side contents verification, independent of attachment execution."""
from datetime import datetime

MISSING = object()
KINDS = {"record_count", "field_present", "field_absent", "field_equals",
         "reference_resolves", "before", "text_contains", "text_excludes", "unchanged", "distinct_identity"}


def lookup(row, path):
    for part in path.split("."):
        if isinstance(row, dict) and part in row:
            row = row[part]
        elif isinstance(row, list) and part.isdigit() and int(part) < len(row):
            row = row[int(part)]
        else:
            return MISSING
    return row


def equal(a, b):
    return type(a) is type(b) and a == b


def select(snapshot, entity, selector):
    rows = snapshot[entity]
    if not isinstance(rows, list) or not isinstance(selector, dict):
        raise ValueError("Invalid entity or selector")
    return [row for row in rows if all(equal(lookup(row, k), v) for k, v in selector.items())]


def observed_value(value):
    return {"present": False} if value is MISSING else {"present": True, "value": value}


def evaluate(assertion, layers):
    kind, layer, entity = (assertion[k] for k in ("assertion", "layer", "entity"))
    if kind not in KINDS or layer not in layers:
        raise ValueError("Unknown assertion or layer")
    selector = assertion.get("selector", {})
    rows = select(layers[layer], entity, selector)
    if kind == "record_count":
        expected = assertion["expected"]
        if type(expected) is not int or expected < 0:
            raise ValueError("Invalid expected count")
        return len(rows) == expected, len(rows)
    if kind == "unchanged":
        if layer != "clinical":
            raise ValueError("Unchanged comparison requires clinical layer")
        original = select(layers["baseline"], entity, selector)
        # Empty whole tables are valid controls; a targeted selector must match.
        matched = not selector or bool(original)
        return matched and rows == original, {"baseline_count": len(original), "clinical_count": len(rows)}
    matches = assertion.get("matches", 1)
    if type(matches) is not int or matches <= 0:
        raise ValueError("Expected positive cardinality")
    if len(rows) != matches:
        return False, {"matched": len(rows), "expected_matches": matches}
    values = [lookup(row, assertion["field"]) for row in rows]
    observed = [observed_value(v) for v in values]
    if kind == "field_present":
        return all(v is not MISSING for v in values), observed
    if kind == "field_absent":
        return all(v is MISSING for v in values), observed
    if kind == "field_equals":
        return all(equal(v, assertion["expected"]) for v in values), observed
    if kind in ("text_contains", "text_excludes"):
        token = assertion["expected"]
        if not isinstance(token, str) or not token:
            raise ValueError("Expected nonempty text token")
        return all(isinstance(v, str) and ((token in v) == (kind == "text_contains")) for v in values), observed
    if kind == "distinct_identity":
        return all(isinstance(v, str) and v for v in values) and len(set(values)) == matches, observed
    targets = select(layers[layer], assertion["target_entity"], assertion.get("target_selector", {}))
    if kind == "reference_resolves":
        ids = {r["documentation_id"] for r in targets}
        return all(isinstance(v, str) and v in ids for v in values), {"values": observed, "target_ids": sorted(ids)}
    if kind == "before":
        if len(targets) != 1 or len(values) != 1:
            return False, {"source_count": len(values), "target_count": len(targets)}
        target = lookup(targets[0], assertion["target_field"])
        return (isinstance(values[0], str) and isinstance(target, str) and
                datetime.fromisoformat(values[0]) < datetime.fromisoformat(target)), {"source": observed, "target": observed_value(target)}
    raise ValueError("Unsupported assertion")


def verify_contents(contract, reality, baseline, clinical):
    if contract.get("schema_version") != 1 or not isinstance(contract.get("scenario_id"), str):
        raise ValueError("Invalid expectation contract")
    assertions = contract["assertions"]
    if not isinstance(assertions, list) or not assertions:
        raise ValueError("Empty expectation contract")
    layers = {"reality": reality, "baseline": baseline, "clinical": clinical}
    results = []
    for index, assertion in enumerate(assertions, 1):
        try:
            passed, observed = evaluate(assertion, layers)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            passed, observed = False, {"error": str(exc)}
        results.append({"index": index, "expectation": assertion, "observed": observed, "passed": bool(passed)})
    return {"schema_version": 1, "scenario_id": contract["scenario_id"],
            "passed": all(row["passed"] for row in results), "results": results}
