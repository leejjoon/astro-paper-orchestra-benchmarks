"""Run the Paper Orchestra CLI with frozen inputs in new, isolated workspaces."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from benchmarks.__main__ import fingerprint
from benchmarks.literature.cases import encode
from benchmarks.literature.suite import LiteratureSuite, doi


def revision(root):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    return {"commit": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain"))}


def run_case(app, root, inputs):
    import bibtexparser

    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = root / "materials"
    raw.mkdir()
    work = root / "work"
    out = work / "literature_agent_output"
    settings = json.loads(inputs["scenario.json"])
    history = []
    for name, text in inputs.items():
        (root / name).write_text(text)
        if name in (
            "idea.md",
            "experimental_log.md",
            "references.txt",
            "references.bib",
            "must_cite.bib",
            "citation_policy.yaml",
        ):
            (raw / name).write_text(text)

    def cli(step, *args):
        start = time.monotonic()
        cmd = [sys.executable, "-B", "run_steps.py", step, "--workdir", str(work), *args]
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
        expected = 3 if step == "research" and settings.get("outage") else 0
        if status != expected:
            raise RuntimeError(f"{step} exited {status}. See {root / 'commands.log'}")

    cli("init", "--materials", str(raw), "--cutoff", settings["cutoff"])
    (work / "outline.json").write_text(inputs["outline.json"])
    flags = ["--mode", settings["mode"]]
    if settings.get("enrich_abstracts"):
        flags.extend(["--enrich-abstracts", settings["enrich_abstracts"]])
    for query in settings["queries"]:
        flags.extend(["--query", query])
    cli("research", *flags, "--frozen", str(root / "catalog.json"))

    def read(name):
        return json.loads((out / name).read_text())

    # Open catalogs also return papers identified only by bibcode, arXiv ID or S2 ID.
    initial = {
        k: doi(p)
        for k, p in read("reading_list.json")["papers"].items()
        if any(value.startswith("doi:") for value in p["ids"])
    }
    if "decisions.yaml" in inputs:
        with (work / "raw_materials/citation_policy.yaml").open("a") as f:
            f.write(inputs["decisions.yaml"])
        cli("review-literature")
    if settings["follow"]:
        for ref in settings["follow"]:
            keys = [k for k, value in initial.items() if value == ref]
            if len(keys) != 1:
                raise ValueError(f"Expected a unique referring key for {ref}")
            flags.extend(["--follow", keys[0]])
        catalog = json.loads(inputs["catalog.json"])
        for page in catalog["search"].values():
            page.reverse()
        (root / "replay.json").write_text(encode(catalog))
        cli("research", *flags, "--frozen", str(root / "replay.json"))
    entries = bibtexparser.loads((out / "references.bib").read_text()).entries
    artifact = {
        "initial_keys": initial,
        "reading_list": read("reading_list.json"),
        "citation_map": read("citation_map.json"),
        "bibliography": [{"key": p["ID"], "doi": p.get("doi", "")} for p in entries],
    }
    (root / "candidate.json").write_text(encode(artifact))
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    app, out = args.app.resolve(), args.out.resolve()
    suite = LiteratureSuite()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = {
        "suite": "literature.discovery",
        "version": suite.version,
        "application": revision(app),
        "benchmark": revision(Path(__file__).resolve().parents[1]),
        "python": sys.version.split()[0],
        "cases": {},
        "model_calls": 0,
        "catalog_calls": 0,
    }
    for case in suite.cases():
        files = suite.inputs(case)
        record = {"inputs_sha256": fingerprint(files)}
        manifest["cases"][case] = record
        try:
            result = suite.evaluate(case, run_case(app, out / case, files))
            record["evaluation"] = result
            print(
                case,
                "PASS" if result["strict"] else "MISS",
                [k for k, v in result["checks"].items() if not v],
            )
        except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
            record["error"] = str(exc)
            print(case, "ERROR", exc)
        (out / "report.json").write_text(encode(manifest))
    rows = manifest["cases"].values()
    if any("error" in r for r in rows):
        return 2
    return 0 if all(r["evaluation"]["strict"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
