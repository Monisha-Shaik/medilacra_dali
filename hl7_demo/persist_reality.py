"""Import, list, and export raw DALI reality snapshots."""
import argparse
import json
from pathlib import Path

from storage_dali import persist_snapshot, export_snapshot, list_runs, qualified_schema
from utils.db import reader, get_db_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="Defaults to MEDILACRA_DB_PATH or data/medilacra.duckdb")
    commands = parser.add_subparsers(dest="command", required=True)
    imp = commands.add_parser("import")
    imp.add_argument("snapshot", type=Path)
    commands.add_parser("list")
    exp = commands.add_parser("export")
    exp.add_argument("run_id")
    exp.add_argument("--out", type=Path, required=True)
    hist = commands.add_parser("history")
    hist.add_argument("run_id")
    args = parser.parse_args()
    db = args.db or get_db_path()
    if args.command == "import":
        result = persist_snapshot(json.loads(args.snapshot.read_text(encoding="utf-8")), db)
        print(json.dumps(result, indent=2))
    elif args.command == "list":
        print(json.dumps(list_runs(db), indent=2, default=str))
    elif args.command == "export":
        data = export_snapshot(args.run_id, db)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        with reader(db_path=str(db)) as con:
            schema = qualified_schema(con)
            rows = con.execute(f"""SELECT patient_id,ingredient_name,administered_at,outcome_type,
                reaction_name,reaction_onset_at,reaction_resolved_at
                FROM {schema}.exposure_history WHERE run_id=? ORDER BY patient_id,administered_at""",
                [args.run_id])
            names = [d[0] for d in rows.description]
            print(json.dumps([dict(zip(names, row)) for row in rows.fetchall()], indent=2, default=str))


if __name__ == "__main__":
    main()
