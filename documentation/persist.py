"""Persist or export documentation/attachment runs in local DuckDB."""
import argparse
import json
from pathlib import Path

from documentation.generators import generate_documentation
from documentation.inspect_attachment import read, write_pair
from storage_dali import export_snapshot
from storage_documentation import (persist_documentation, persist_attachment, list_runs,
                                   export_documentation, export_attachment)
from utils.db import get_db_path


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default=get_db_path())
    cmds = p.add_subparsers(dest="command", required=True)
    imp = cmds.add_parser("import")
    imp.add_argument("baseline", type=Path)
    imp.add_argument("evidence", type=Path)
    gen = cmds.add_parser("generate")
    gen.add_argument("reality_run_id")
    gen.add_argument("--version", choices=["2", "3"], default="2")
    gen.add_argument("--profile", help="Explicit v3 assertion profile ID")
    att = cmds.add_parser("attach")
    att.add_argument("documentation_run_id")
    att.add_argument("configuration", type=Path)
    ls = cmds.add_parser("list")
    ls.add_argument("kind", choices=("documentation", "attachment"))
    exp = cmds.add_parser("export")
    exp.add_argument("kind", choices=("documentation", "attachment"))
    exp.add_argument("run_id")
    exp.add_argument("--out", required=True, type=Path)
    exp.add_argument("--evidence-out", required=True, type=Path)
    a = p.parse_args(argv)
    if a.command == "import":
        result = persist_documentation(read(a.baseline), read(a.evidence), a.db)
    elif a.command == "generate":
        baseline, evidence = generate_documentation(export_snapshot(a.reality_run_id, a.db), version=a.version, profile=a.profile)
        result = persist_documentation(baseline, evidence, a.db)
        result["generator_version"] = evidence["generator_version"]
    elif a.command == "attach":
        result = persist_attachment(a.documentation_run_id, read(a.configuration), a.db)
    elif a.command == "list":
        result = list_runs(a.kind, a.db)
    else:
        load = export_documentation if a.kind == "documentation" else export_attachment
        snapshot, evidence = load(a.run_id, a.db)
        write_pair(a.out, a.evidence_out, snapshot, evidence, (a.db,))
        result = {"run_id": a.run_id, "out": str(a.out), "evidence_out": str(a.evidence_out)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
