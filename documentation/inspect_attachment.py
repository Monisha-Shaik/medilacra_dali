"""Apply JSON attachment configuration to an existing documentation baseline."""
import argparse
import json
from pathlib import Path
from .attachment import attach_documentation


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_pair(out, evidence_out, variant, evidence, protected=()):
    paths = [Path(p).resolve() for p in (out, evidence_out, *protected)]
    if len(set(paths)) != len(paths):
        raise ValueError("Input and output paths must be distinct")
    for path, data in zip(paths[:2], (variant, evidence)):
        if path.exists() and read(path) != data:
            raise ValueError(f"Output exists with different contents: {path}")
    for path, data in zip(paths[:2], (variant, evidence)):
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("configuration", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--evidence-out", required=True, type=Path)
    args = parser.parse_args(argv)
    variant, evidence = attach_documentation(read(args.baseline), read(args.configuration))
    write_pair(args.out, args.evidence_out, variant, evidence, (args.baseline, args.configuration))
    print(f"Attachment run: {variant['attachment_run_id']}")
    print(f"Changed records: {len(evidence['changes'])}")
    print(f"Audited operations: {len(evidence['operations'])}")


if __name__ == "__main__":
    main()
