"""Export, verify or restore a DALI clinical dataset package."""
import argparse
import json
from pathlib import Path
from utils.db import get_db_path
from .packages import export_package, inspect_package, import_package


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default=get_db_path())
    commands = p.add_subparsers(dest="action", required=True)
    exp = commands.add_parser("export")
    exp.add_argument("run_id")
    exp.add_argument("--out", type=Path, required=True)
    exp.add_argument("--clinical-only", action="store_true")
    for action in ("verify", "import"):
        cmd = commands.add_parser(action)
        cmd.add_argument("package", type=Path)
    args = p.parse_args(argv)
    if args.action == "export":
        data = export_package(args.db, args.run_id, clinical_only=args.clinical_only)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("xb") as stream:
            stream.write(data)
        print(args.out)
    elif args.action == "verify":
        print(json.dumps(inspect_package(args.package.read_bytes())[0], indent=2))
    else:
        print(json.dumps(import_package(args.db, args.package.read_bytes()), indent=2))


if __name__ == "__main__":
    main()
