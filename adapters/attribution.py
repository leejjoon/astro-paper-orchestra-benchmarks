"""Run the local paper-opening review against fixed claims. No model or catalog calls."""

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from benchmarks.__main__ import fingerprint
from benchmarks.related_work.cases import encode
from benchmarks.related_work.suite import AttributionSuite

from .literature import revision


def run_case(app, root, files):
    import bibtexparser

    root.mkdir(mode=0o700)
    work = root / "work"
    raw = root / "materials"
    template = root / "template"
    raw.mkdir()
    template.mkdir()
    for name, content in files.items():
        folder = root
        if name in (
            "idea.md",
            "experimental_log.md",
            "references.bib",
            "citation_policy.yaml",
            "literature_passages.json",
        ):
            folder = raw
        elif name in ("template.tex", "guidelines.md"):
            folder = template
        (folder / name).write_text(content, encoding="utf-8")
    (template / "references.bib").write_text(files["prior.bib"])
    (root / "empty.json").write_text("{}")
    settings = json.loads(files["scenario.json"])
    history = []

    def cli(step, *args):
        cmd = [sys.executable, "-B", "run_steps.py", step, "--workdir", work, *args]
        start = time.monotonic()
        with (root / "commands.log").open("a") as log:
            status = subprocess.run(
                cmd,
                cwd=app,
                stdout=log,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHON_DOTENV_DISABLED": "1"},
                timeout=90,
            ).returncode
        history.append(
            {"step": step, "exit": status, "seconds": round(time.monotonic() - start, 4)}
        )
        (root / "commands.json").write_text(encode(history))
        if status != 0 and not (step == "literature" and status == 3):
            raise RuntimeError(f"{step} exited {status}. See the case log.")
        return status

    cli("init", "--materials", raw, "--template", template, "--cutoff", settings["cutoff"])
    (work / "outline.json").write_text(files["outline.json"])
    cli("research", "--mode", settings["mode"], "--frozen", root / "empty.json")
    status = cli("literature", "--claims", root / "claims.json", "--no-compile")
    report = json.loads((work / "literature_agent_output" / "literature_claims.json").read_text())
    if report["ready"] is not (status == 0):
        raise ValueError("Claim report disagrees with command status")
    latex = work / "latex_writeup"
    bib = (latex / "references.bib").read_text()
    artifact = {
        "report": report,
        "template": (latex / "template.tex").read_text(),
        "skeleton": (latex / "template_skeleton.tex").read_text(),
        "prior_bib_preserved": bib == files["prior.bib"],
        "bibliography": [
            {"key": e["ID"], "title": e["title"]} for e in bibtexparser.loads(bib).entries
        ],
    }
    (root / "candidate.json").write_text(encode(artifact))
    return artifact


def summary(records):
    counts = Counter()
    for record in records.values():
        if "error" in record:
            counts["errors"] += 1
            continue
        result = record["evaluation"]
        counts["strict"] += result["strict"]
        counts[result["expected"] + "_to_" + result["observed"]] += 1
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    suite = AttributionSuite()
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", action="append", choices=suite.cases())
    args = parser.parse_args()
    app, out = args.app.resolve(), args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {
        "suite": "related-work.attribution",
        "version": suite.version,
        "application": revision(app),
        "benchmark": revision(Path(__file__).resolve().parents[1]),
        "model_calls": 0,
        "catalog_calls": 0,
        "python": sys.version.split()[0],
        "cases": {},
    }
    for name in dict.fromkeys(args.case or suite.cases()):
        files = suite.inputs(name)
        record = {"inputs_sha256": fingerprint(files)}
        report["cases"][name] = record
        try:
            candidate = run_case(app, out / name, files)
            result = record["evaluation"] = suite.evaluate(name, candidate)
            print(
                name,
                result["expected"],
                "->",
                result["observed"],
                "PASS" if result["strict"] else "MISS",
                flush=True,
            )
        except (
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            TypeError,
            subprocess.TimeoutExpired,
        ) as exc:
            record["error"] = str(exc)
            print(name, "ERROR", exc, flush=True)
        report["summary"] = summary(report["cases"])
        (out / "report.json").write_text(encode(report))
    print(report["summary"])
    if report["summary"].get("errors"):
        return 2
    return int(report["summary"]["strict"] != len(report["cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
