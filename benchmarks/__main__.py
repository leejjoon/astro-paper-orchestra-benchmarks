"""List evaluation stages, export synthetic inputs or grade one candidate offline."""

import argparse
import hashlib
import json
from pathlib import Path

from .catalog import STAGES, registered


def fingerprint(files):
    payload = json.dumps(files, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    suites = registered()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List stages, available suites and case names")
    for name, action, target in (
        ("export", "Write case inputs into a new directory", "directory"),
        ("score", "Evaluate one JSON artifact", "candidate"),
    ):
        cmd = commands.add_parser(name, help=action)
        cmd.add_argument("suite", choices=suites)
        cmd.add_argument("case")
        cmd.add_argument(target, type=Path)
    args = parser.parse_args(argv)
    if args.command == "list":
        for name, stage in STAGES.items():
            active = [key for key in suites if key.split(".")[0] == name]
            print(f"{name} [{'available' if active else 'planned'}]  {stage.question}")
            for key in active:
                print(f"  {key} v{suites[key].version}  " + ", ".join(suites[key].cases()))
        return 0
    suite = suites[args.suite]
    try:
        files = suite.inputs(args.case)
        result = {
            "suite": args.suite,
            "version": suite.version,
            "case": args.case,
            "inputs_sha256": fingerprint(files),
        }
        if args.command == "export":
            args.directory.mkdir(mode=0o700, parents=True, exist_ok=False)
            for name, content in files.items():
                (args.directory / name).write_bytes(content.encode("utf-8"))
        else:
            artifact = json.loads(args.candidate.read_text(encoding="utf-8"))
            result["evaluation"] = suite.evaluate(args.case, artifact)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if args.command == "export" or result["evaluation"]["strict"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
