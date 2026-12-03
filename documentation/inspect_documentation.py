"""Generate a baseline JSON file and a separate evaluation-only provenance file."""
import argparse
import json
from pathlib import Path

from .generators import generate_documentation, snapshot_tables


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reality", type=Path, help="Existing raw longitudinal reality JSON")
    parser.add_argument("--out", type=Path, required=True, help="Clinical documentation JSON")
    parser.add_argument("--evidence-out", type=Path, required=True, help="Separate evaluation-only JSON")
    parser.add_argument("--catalog", type=Path, default=None)
    parser.add_argument("--version", choices=["2", "3"], default="2")
    parser.add_argument("--profile", help="Explicit v3 assertion profile ID")
    args = parser.parse_args(argv)
    paths = [p.resolve() for p in (args.reality, args.out, args.evidence_out)]
    if len(set(paths)) != 3:
        parser.error("Reality, documentation and evidence must use distinct paths")
    if args.catalog and args.catalog.resolve() in paths[1:]:
        parser.error("Do not overwrite the terminology catalog")
    reality = json.loads(args.reality.read_text(encoding="utf-8"))
    baseline, evidence = generate_documentation(reality, args.catalog, version=args.version, profile=args.profile)
    # Refuse to overwrite either output unless identical. Keep existing evidence intact.
    outputs = [(args.out, baseline), (args.evidence_out, evidence)]
    for path, data in outputs:
        if path.exists() and json.loads(path.read_text(encoding="utf-8")) != data:
            parser.error(f"Output exists with different contents: {path}")
    for path, data in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Documentation run: {baseline['documentation_run_id']}")
    for table in snapshot_tables(baseline):
        print(f"{table:30} {len(baseline[table]):6}")
    print(f"Documentation: {args.out}")
    print(f"Evaluation-only evidence: {args.evidence_out}")


if __name__ == "__main__":
    main()
