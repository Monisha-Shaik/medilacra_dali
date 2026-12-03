"""Execute registered clinical scenarios through the existing DALI APIs."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from hashlib import sha256

from hl7_demo.controlled_reality import generate_fixture, fixture_options
from storage_dali import persist_snapshot, export_snapshot
from storage_documentation import (persist_documentation, restore_attachment,
    export_documentation, export_attachment, validate_baseline)
from .experiment_evidence import validate_attachment_evidence
from .attachment import attach_documentation, require, validate_config
from .cases import mislabeled_reaction_config
from .extended import resolve_profile
from .generators import generate_documentation, digest, snapshot_tables
from .expected_contents import verify_contents
from .experiment_packages import create_experiment_package, inspect_experiment_package
from dataset_registry import save_dataset_name
from clinical_registry import save_clinical_name
from experiment_registry import save_experiment_name

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "config/scenarios/scenario-register.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def scenario_catalog():
    register = read_json(REGISTER)
    require(register["schema_version"] == 1, "Unsupported scenario register")
    cases = register["cases"]
    require(len({case["id"] for case in cases}) == len(cases), "Duplicate scenario ID")
    return {case["id"]: case for case in cases}


def get_scenario(case_id):
    cases = scenario_catalog()
    require(case_id in cases, "Unknown or deferred scenario")
    return cases[case_id]


def contract_for(case):
    contract = read_json(ROOT / case["expected_contents"])
    require(contract["scenario_id"] == case["id"], "Expectation scenario mismatch")
    return contract


def compatible(case, reality, doc):
    return (doc.get("generator_version") == "3"
            and reality["generation"].get("fixture_id") == case["reality_fixture"]
            and doc.get("assertion_profile") == resolve_profile(reality, case["documentation_profile"]))


def configuration_for(case, reality, baseline, doc):
    require(compatible(case, reality, doc), "Scenario requires matching controlled reality and v3 profile")
    if case["builder"] == "mislabeled_ibuprofen":
        candidates = [row for row in baseline["recorded_reactions"]
                      if row.get("classification") == "nonallergic_reaction"]
        require(len(candidates) == 1, "Expected exactly one nonallergic reaction")
        terms = [t for t in doc["terminology_catalog"]["entries"]
                 if t["role"] == "ingredient" and t["code"] == "5640"]
        require(len(terms) == 1, "Expected ibuprofen ingredient binding")
        config = mislabeled_reaction_config(baseline, candidates[0]["documentation_id"],
                 {k: terms[0][k] for k in ("system", "code", "display")})
        config.update(case_id=case["id"], description=case["title"])
    else:
        require(case["builder"] is None, "Unknown scenario builder")
        config = read_json(ROOT / case["attachment_config"])
    validate_config(config)
    require(config["case_id"] == case["id"], "Scenario configuration mismatch")
    return config


def scenario_report(case, reality, baseline, doc, variant, mutation):
    config = configuration_for(case, reality, baseline, doc)
    require(mutation["configuration"] == config, "Stored configuration differs from registered scenario")
    validate_baseline(baseline, doc, reality)
    validate_attachment_evidence(baseline, variant, mutation, reality)
    contract = contract_for(case)
    report = verify_contents(contract, reality, baseline, variant)
    report.update(register_sha256=digest(read_json(REGISTER)), scenario_sha256=digest(case),
                  contract_sha256=digest(contract), configuration_sha256=digest(config),
                  reality_run_id=reality["generation"]["run_id"], reality_sha256=digest(reality),
                  documentation_run_id=baseline["documentation_run_id"], documentation_sha256=digest(baseline),
                  attachment_run_id=variant["attachment_run_id"], attachment_sha256=digest(variant),
                  generator_version=doc["generator_version"], engine_version=mutation["engine_version"],
                  source_revision=reality["generation"].get("source_revision"),
                  counts={t: len(variant[t]) for t in snapshot_tables(variant)})
    return report


def prepare(case_id, *, reality=None, baseline=None, doc=None):
    case = get_scenario(case_id)
    if reality is None:
        reality = generate_fixture(case["reality_fixture"])
    if baseline is None and doc is None:
        baseline, doc = generate_documentation(reality, version="3", profile=case["documentation_profile"])
    require(baseline is not None and doc is not None, "Baseline and evidence must be supplied together")
    raw_before, base_before = digest(reality), digest(baseline)
    config = configuration_for(case, reality, baseline, doc)
    variant, mutation = attach_documentation(baseline, config)
    require(digest(reality) == raw_before and digest(baseline) == base_before, "Source was mutated")
    report = scenario_report(case, reality, baseline, doc, variant, mutation)
    return reality, baseline, doc, variant, mutation, report


def stored_report(case_id, db, experiment_id):
    variant, mutation = export_attachment(experiment_id, db)
    baseline, doc = export_documentation(mutation["documentation_run_id"], db)
    reality = export_snapshot(doc["reality_run_id"], db)
    return scenario_report(get_scenario(case_id), reality, baseline, doc, variant, mutation)


def preview_registered(case_id, reality, baseline, doc, proposed):
    config = configuration_for(get_scenario(case_id), reality, baseline, doc)
    require(proposed == config, "Registered scenario was edited; use a custom configuration instead")
    _, _, _, variant, mutation, report = prepare(case_id, reality=reality, baseline=baseline, doc=doc)
    require(report["passed"], "Registered scenario failed expected contents")
    matches = [{"step": i + 1, "operation": op["operation"], "entity": op["entity"],
                "matches": 1 if op["operation"] == "add_record" else op["expected_matches"]}
               for i, op in enumerate(config["operations"])]
    return {"source_sha256": digest(baseline), "proposed_sha256": digest(proposed),
            "configuration": config, "variant": variant, "evidence": mutation, "matches": matches,
            "scenario_report": report}


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run(case_id, db, out=None):
    if out is not None:
        target = Path(out) / case_id
        require(not target.exists() or not any(target.iterdir()), "Choose a fresh evidence output directory")
    reality, baseline, doc, variant, mutation, report = prepare(case_id)
    if out is not None:
        out = Path(out)
        write_json(out / case_id / "verification.json", report)
        write_json(out / case_id / "expected.json", contract_for(get_scenario(case_id)))
    require(report["passed"], f"{case_id}: expected contents failed; nothing persisted")
    case = get_scenario(case_id)
    raw = persist_snapshot(reality, db)
    base = persist_documentation(baseline, doc, db)
    att = restore_attachment(baseline["documentation_run_id"], variant, mutation, db)
    if raw["imported"]:
        save_dataset_name(db, raw["run_id"], case["reality_fixture"])
    if base["imported"]:
        save_clinical_name(db, base["run_id"], case["documentation_profile"])
    if att["imported"]:
        save_experiment_name(db, att["run_id"], case_id + " — " + case["title"])
    require(stored_report(case_id, db, att["run_id"]) == report, "Persisted contents differ")
    receipt = {"case_id": case_id, "passed": True,
               "reality_run_id": raw["run_id"], "documentation_run_id": base["run_id"],
               "attachment_run_id": att["run_id"], "assertions": len(report["results"]),
               "imported": {"reality": raw["imported"], "documentation": base["imported"],
                            "attachment": att["imported"]}}
    if out is not None:
        folder = out / case_id
        research = create_experiment_package(variant, case_id + " — " + case["title"],
            baseline=baseline, reality=reality, documentation_evidence=doc, mutation_evidence=mutation,
            reality_name=case["reality_fixture"], source_name=case["documentation_profile"])
        clinical = create_experiment_package(variant, "Clinical dataset")
        require(inspect_experiment_package(research)[1:] == (variant, baseline, reality, doc, mutation),
                "Research package roundtrip mismatch")
        require(inspect_experiment_package(clinical)[1] == variant, "Clinical package roundtrip mismatch")
        for name, data in (("research.zip", research), ("clinical.zip", clinical)):
            (folder / name).write_bytes(data)
        receipt["exports"] = {name: {"bytes": len(data), "sha256": sha256(data).hexdigest()}
                              for name, data in (("research.zip", research), ("clinical.zip", clinical))}
        write_json(folder / "receipt.json", receipt)
    return receipt


def run_all(db, out):
    target = Path(out)
    require(not target.exists() or not any(target.iterdir()), "Choose a fresh evidence output directory")
    receipts = []
    for case_id in scenario_catalog():
        receipts.append(run(case_id, db, out))
    summary = {"schema_version": 1, "register_sha256": digest(read_json(REGISTER)),
               "passed": all(r["passed"] for r in receipts), "case_count": len(receipts),
               "assertion_count": sum(r["assertions"] for r in receipts), "cases": receipts}
    write_json(Path(out) / "summary.json", summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    single = commands.add_parser("run")
    single.add_argument("case_id", choices=list(scenario_catalog()))
    single.add_argument("--db", required=True)
    single.add_argument("--out", type=Path)
    all_cases = commands.add_parser("run-all")
    all_cases.add_argument("--db", required=True)
    all_cases.add_argument("--out", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("case_id", choices=list(scenario_catalog()))
    verify.add_argument("--db", required=True)
    verify.add_argument("--experiment-id", required=True)
    verify.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        result = run(args.case_id, args.db, args.out)
    elif args.command == "run-all":
        result = run_all(args.db, args.out)
    else:
        result = stored_report(args.case_id, args.db, args.experiment_id)
        if args.out:
            write_json(args.out, result)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
