"""Verify a completed corpus, then restore it twice without generating new clinical data."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from dataset_registry import dataset_registry
from clinical_registry import clinical_registry
from experiment_registry import experiment_registry
from storage_dali import export_snapshot
from storage_documentation import export_documentation, export_attachment
from .attachment import require
from .generators import digest
from .packages import MAX_BYTES, _read_json
from .experiment_packages import inspect_experiment_package, import_experiment_package
from .scenarios import (REGISTER, scenario_catalog, contract_for, scenario_report,
                        stored_report, read_json, write_json)

CASE_FILES = {"expected.json", "verification.json", "receipt.json", "research.zip", "clinical.zip"}
IDS = ("reality_run_id", "documentation_run_id", "attachment_run_id")
IMPORTS = ("reality_imported", "documentation_imported", "attachment_imported")


def read_bounded(path):
    require(path.is_file() and not path.is_symlink(), f"Not a regular corpus file: {path}")
    require(path.stat().st_size <= MAX_BYTES, f"Oversized corpus file: {path}")
    return path.read_bytes()


def json_file(path):
    return _read_json(read_bounded(path))


def file_inventory(folder, names):
    require(folder.is_dir() and not folder.is_symlink(), f"Missing or invalid folder: {folder}")
    require({p.name for p in folder.iterdir()} == set(names), f"Unexpected or missing files: {folder}")


def artifact_case(folder, case, summary_receipt):
    case_id = case["id"]
    file_inventory(folder, CASE_FILES)
    receipt = json_file(folder / "receipt.json")
    require(receipt == summary_receipt and receipt["case_id"] == case_id and receipt["passed"] is True,
            "Receipt differs from successful summary")
    contract = json_file(folder / "expected.json")
    require(contract == contract_for(case), "Expected contents contract differs from current register")
    stored = json_file(folder / "verification.json")
    packages = {}
    require(set(receipt["exports"]) == {"research.zip", "clinical.zip"}, "Unexpected export inventory")
    for name in ("research.zip", "clinical.zip"):
        data = read_bounded(folder / name)
        require(receipt["exports"][name] == {"bytes": len(data), "sha256": sha256(data).hexdigest()},
                f"{name}: receipt checksum or size mismatch")
        packages[name] = data
    manifest, variant, baseline, reality, doc, mutation = inspect_experiment_package(packages["research.zip"])
    require(manifest["package_type"] == "experiment-research" and reality is not None, "Expected research package")
    clinical, attached, *research = inspect_experiment_package(packages["clinical.zip"])
    require(clinical["package_type"] == "experiment-clinical-only" and all(x is None for x in research)
            and attached == variant, "Clinical-only isolation or content mismatch")
    report = scenario_report(case, reality, baseline, doc, variant, mutation)
    require(report["passed"] and report == stored, "Recomputed report differs from saved successful report")
    require(receipt["assertions"] == len(report["results"]) and
            all(receipt[k] == report[k] for k in IDS), "Receipt identities or assertion count mismatch")
    return {"report": report, "research_bytes": packages["research.zip"],
            "content": (reality, baseline, doc, variant, mutation),
            "export_checks": receipt["exports"]}


def inventory(db):
    return {key: {row["run_id"] for row in registry(db)}
            for key, registry in zip(IDS, (dataset_registry, clinical_registry, experiment_registry))}


def check_restored(db, case_id, item):
    r = item["report"]
    rid, did, aid = (r[k] for k in IDS)
    raw, baseline, doc, variant, mutation = item["content"]
    require(export_snapshot(rid, db) == raw, f"{case_id}: restored reality differs")
    require(export_documentation(did, db) == (baseline, doc), f"{case_id}: restored documentation differs")
    require(export_attachment(aid, db) == (variant, mutation), f"{case_id}: restored attachment differs")
    require(stored_report(case_id, db, aid) == r, f"{case_id}: restored verification differs")


def validate_corpus(source, restore_db, progress=None):
    """Strict current-register audit; fail closed and do not overwrite any source artifacts.

    progress is a caller-owned report updated after each successful stage.
    Restore uses existing per-layer transactions, not one corpus-wide transaction.
    """
    source, db = Path(source).resolve(), Path(restore_db).resolve()
    require(not db.exists() and not db.with_suffix(db.suffix + ".wal").exists(),
            "Choose a fresh restore database")
    require(not db.is_relative_to(source), "Restore database must be outside source evidence")
    cases = scenario_catalog()
    state = progress if progress is not None else {}
    state.update(schema_version=1, passed=False, source=str(source), restore_db=str(db),
                 observed_at=datetime.now(timezone.utc).isoformat(), stages=[], cases={},
                 scope="Engineering integrity and current-register contents only; no clinical validation or blinded-delivery claim")
    file_inventory(source, set(cases) | {"summary.json"})
    summary = json_file(source / "summary.json")
    require(summary["schema_version"] == 1 and summary["passed"] is True
            and summary["register_sha256"] == digest(read_json(REGISTER)), "Summary register or status mismatch")
    receipts = {r["case_id"]: r for r in summary["cases"]}
    require(len(summary["cases"]) == len(receipts) == len(cases) == summary["case_count"]
            and set(receipts) == set(cases), "Incomplete or duplicate scenario coverage")
    state["register_sha256"] = summary["register_sha256"]
    state["summary_sha256"] = sha256(read_bounded(source / "summary.json")).hexdigest()
    items, fixture_ids, profile_ids = {}, {}, {}
    expected_ids = {k: set() for k in IDS}
    for key, case in cases.items():
        item = artifact_case(source / key, case, receipts[key])
        items[key] = item
        r = item["report"]
        for id_key in IDS:
            expected_ids[id_key].add(r[id_key])
        fixture = case["reality_fixture"]
        profile = (fixture, case["documentation_profile"])
        require(fixture_ids.setdefault(fixture, r[IDS[0]]) == r[IDS[0]], "Shared reality identity differs")
        require(profile_ids.setdefault(profile, r[IDS[1]]) == r[IDS[1]], "Shared documentation identity differs")
        state["cases"][key] = {**{k: r[k] for k in IDS}, "assertions": len(r["results"]),
                               "exports": item["export_checks"], "artifact_verified": True,
                               "contract_sha256": r["contract_sha256"]}
    total = sum(len(i["report"]["results"]) for i in items.values())
    require(total == summary["assertion_count"], "Assertion total mismatch")
    require(len(expected_ids[IDS[0]]) == len(fixture_ids)
            and len(expected_ids[IDS[1]]) == len(profile_ids)
            and len(expected_ids[IDS[2]]) == len(cases), "Distinct dataset identity mismatch")
    state.update(case_count=len(cases), assertion_count=total, package_count=2*len(cases),
                 expected_inventory={k: len(v) for k,v in expected_ids.items()})
    state["stages"].append("all_artifacts_verified")
    db.parent.mkdir(parents=True, exist_ok=True)
    for pass_number in (1, 2):
        for key, item in items.items():
            r = item["report"]
            restored = import_experiment_package(db, item["research_bytes"])
            require(all(restored[k] == r[k] for k in IDS), f"{key}: restore identity mismatch")
            if pass_number == 2:
                require(not any(restored[k] for k in IMPORTS), f"{key}: repeated restore inserted data")
            else:
                require(restored["attachment_imported"], f"{key}: first restore did not insert experiment")
            check_restored(db, key, item)
            state["cases"][key][f"restore_{pass_number}"] = {k: restored[k] for k in IMPORTS}
        require(inventory(db) == expected_ids, "Restored database inventory mismatch")
        state["stages"].append("restore_verified" if pass_number == 1 else "repeat_restore_verified")
    state["restored_inventory"] = {k: len(v) for k,v in inventory(db).items()}
    state["passed"] = True
    return state


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--restore-db", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    out, source, db = args.out.resolve(), args.source.resolve(), args.restore_db.resolve()
    if out.exists() or out == db or out.is_relative_to(source):
        parser.error("Choose a fresh report path outside source evidence and restore database")
    report = {"schema_version": 1, "passed": False}
    try:
        validate_corpus(source, db, report)
    except Exception as exc:
        report.update(passed=False, error=f"{type(exc).__name__}: {exc}")
    write_json(out, report)
    print(json.dumps({k:v for k,v in report.items() if k != "cases"}, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
