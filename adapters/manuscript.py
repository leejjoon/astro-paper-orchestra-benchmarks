"""Offline two-night correction trial through the real Paper Orchestra CLI."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

from benchmarks import fingerprint
from benchmarks.manuscript.experiment import SEED, inputs, reduce_visits


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def command(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, encoding="utf-8").strip()


def version(root):
    return {
        "commit": command("git", "rev-parse", "HEAD", cwd=root),
        "dirty": bool(command("git", "status", "--porcelain", cwd=root)),
    }


class Trial:
    def __init__(self, app, root):
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=False, mode=0o700)
        self.app = app.resolve()
        self.study = self.root / "study"
        shutil.copytree(self.app / "design/examples/velocity", self.study)
        self.work = self.root / "work"
        self.latex = self.work / "latex_writeup"
        self.log = self.work / "raw_materials/experimental_log.md"
        self.raw = self.latex / "raw_draft_paper.tex"
        self.archive = self.root / "objects"
        self.archive.mkdir()
        self.records = []
        self.env = dict(os.environ, PYTHON_DOTENV_DISABLED="1", PYTHONDONTWRITEBYTECODE="1")
        save(
            self.root / "run.json",
            {
                "schemaVersion": 1,
                "seed": SEED,
                "inputs_sha256": fingerprint(inputs()),
                "app": version(self.app),
                "study": inventory(self.study),
                "benchmark": version(Path(__file__).resolve().parents[1]),
                "python": platform.python_version(),
                "matplotlib": command(
                    sys.executable, "-c", "import matplotlib; print(matplotlib.__version__)"
                ),
                "tex": command("pdflatex", "--version").splitlines()[0],
                "bibtex": command("bibtex", "--version").splitlines()[0],
                "pdftotext": subprocess.check_output(
                    ["pdftotext", "-v"], stderr=subprocess.STDOUT, encoding="utf-8"
                ).splitlines()[0],
                "inference": "scripted inputs, requests unmetered",
                "author": "scripted",
            },
        )

    def snapshot(self):
        files = {}
        for path in sorted(self.work.rglob("*")):
            if path.is_file():
                key = digest(path)
                obj = self.archive / key
                if not obj.exists():
                    shutil.copyfile(path, obj)
                files[str(path.relative_to(self.work))] = key
        return files

    def step(self, name, *args, expected=0):
        before = self.snapshot()
        cmd = [
            sys.executable,
            "-B",
            str(self.app / "run_steps.py"),
            name,
            "--workdir",
            str(self.work),
            *map(str, args),
        ]
        start = time.monotonic()
        result = subprocess.run(
            cmd,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            timeout=240,
        )
        log = self.root / f"{len(self.records):02d}-{name}.txt"
        log.write_text(result.stdout, encoding="utf-8")
        self.records.append(
            {
                "command": cmd,
                "seconds": round(time.monotonic() - start, 3),
                "exit": result.returncode,
                "expected": expected,
                "log": log.name,
                "before": before,
                "after": self.snapshot(),
            }
        )
        save(self.root / "steps.json", self.records)
        if result.returncode != expected:
            raise ValueError(
                f"Unexpected exit {result.returncode} in {log}\n{result.stdout[-650:]}"
            )
        return result.stdout

    def register(self, label, results):
        lines = self.log.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if not line.startswith("| Velocity shift |") or "superseded" in line:
                continue
            fields = line.split("|")
            sample = "Residual" if fields[2].strip() == "Drift correction" else fields[5].strip()
            value, error = results[sample]
            fields[3], fields[6] = f" {value} ", f" {error} "
            lines[i] = "|".join(fields)
        self.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
        plot = self.root / label
        script = self.study / "figures/plot_velocity.py"
        subprocess.run([sys.executable, "-B", script, self.log, plot], env=self.env, check=True)
        save(plot / "estimates.json", results)
        caption = read(self.study / "template/figures/info.json")[0]["caption"]
        self.step(
            "add-figure",
            "--file",
            plot / "velocity.pdf",
            "--values",
            plot / "values.json",
            "--data",
            self.log,
            "--caption",
            caption,
            "--script",
            script,
        )
        self.step("materials")

    def write(self):
        self.step("review-outline")
        self.step("research", "--mode", "library-only")
        self.step("literature", "--claims", self.study / "writing/claims.json", "--no-compile")
        self.step("write", "--from-outline")

    def propose(self, label, response, draft):
        path = self.root / f"{label}.json"
        save(path, response)
        self.step("propose-revisions", "--from-tex", draft, "--findings", path)
        return read(self.work / "state.json")["propose-revisions"]["review"]

    def capture(self, number):
        self.step("review-draft")
        self.step("review-figures")
        folder = self.work / f"refine/round_{number}"
        draft = folder / "final_refined_paper.tex"
        figure = read(self.work / "figure-review.json")
        panel = figure["figures"]["velocity.pdf"]
        review = read(folder / "final_refined_paper_review.json")
        return {
            "tex": draft.read_text(encoding="utf-8"),
            "measurements": read(self.work / "materials.json")["measurements"],
            "log": (folder / "sources/log.md").read_text(encoding="utf-8"),
            "panels": panel["panels"],
            "plot_sha256": digest(folder / "figures/velocity.pdf"),
            "figure_issues": figure["issues"] + panel["issues"],
            "warnings": review["measurements"],
            "incomplete": review["counts"]["incomplete"],
            "decisions": read(folder / "decisions.json"),
        }

    def run(self):
        files = inputs()
        (self.root / "observations.csv").write_text(files["observations.csv"], encoding="utf-8")
        self.step("init", "--materials", self.study / "raw_materials", "--cutoff", "2026-01")
        shutil.copy(self.study / "writing/template.tex", self.latex)
        shutil.copy(self.study / "writing/literature_passages.json", self.work / "raw_materials")
        shutil.copy(self.study / "outline.json", self.work)
        self.register("initial", reduce_visits(files, False))
        self.write()
        base = self.raw.read_text(encoding="utf-8")
        response = read(self.study / "revisions/findings.json")
        # First round approves an unrelated editorial change. The correct draft
        # already contains the qualified science statement.
        response["findings"] = [f for f in response["findings"] if f["category"] != "science"]
        token = self.propose("editorial", response, self.raw)
        self.step(
            "apply-revisions",
            "--review",
            token,
            "--accept",
            "tone",
            "--reject",
            "spacing",
            "--build",
        )
        approved = self.capture(1)
        old = self.work / "refine/round_1"
        previous = old / "final_refined_paper.tex"
        pending = self.propose(
            "pending", {"complete": True, "findings": [], "questions": []}, previous
        )
        original = inventory(old)

        (self.root / "correction.csv").write_text(files["correction.csv"], encoding="utf-8")
        self.register("corrected", reduce_visits(files, True))
        blocked = self.step("apply-revisions", "--review", pending, expected=1)
        self.step("review-outline")
        stale = {
            "blocked": "sources or build files changed" in blocked,
            "outline": read(self.work / "outline-review.json")["warnings"],
        }
        # Review a copy of the actual approved manuscript with the new figure
        # and log. Its old directory remains intact for recovery.
        copy = self.latex / "prior.tex"
        shutil.copy(previous, copy)
        self.step("review-draft", "--tex", copy)
        stale["warnings"] = read(self.latex / "prior_review.json")["measurements"]
        self.relink(approved["measurements"])
        self.write()
        fixes = self.changes(base, self.raw.read_text(encoding="utf-8"))
        token = self.propose(
            "dependent", {"complete": True, "findings": fixes, "questions": []}, copy
        )
        self.step(
            "apply-revisions", "--review", token, "--accept", *[f["id"] for f in fixes], "--build"
        )
        revised = self.capture(2)
        restored = self.root / "restored"
        for name, key in original.items():
            dest = restored / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.archive / key, dest)
        recovered = inventory(old) == inventory(restored) == original
        return {
            "schemaVersion": 1,
            "inputs_sha256": fingerprint(files),
            "approved": approved,
            "revised": revised,
            "stale": stale,
            "recovered": recovered,
            "rebuilt": self.rebuild(),
            "commands": len(self.records),
        }

    def relink(self, previous):
        plan = read(self.work / "outline.json")
        section = next(s for s in plan["section_plan"] if s["section_title"] == "Results")
        sub = section["subsections"][0]
        rows = read(self.work / "materials.json")["measurements"]
        for old, row in zip(previous, rows, strict=True):
            if old["id"] == row["id"]:
                continue
            (idx,) = [
                i for i, link in enumerate(sub["claim_links"]) if old["id"] in link["evidence_ids"]
            ]
            sub["content_bullets"][idx] = sub["content_bullets"][idx].replace(
                old["value"], row["value"]
            )
            sub["claim_links"][idx]["evidence_ids"] = [row["passageId"], row["id"]]
        save(self.work / "outline.json", plan)

    def changes(self, before, after):
        # The regenerated manuscript supplies the changed measurement lines
        # only. Applying to the approved text must retain editorial decisions.
        rows = read(self.work / "materials.json")["measurements"]
        fixes = []
        for i, (old, new) in enumerate(
            zip(before.splitlines(), after.splitlines(), strict=True), 1
        ):
            if old == new:
                continue
            (row,) = [r for r in rows if r["id"] in new or r["value"] in new]
            fixes.append(
                {
                    "id": f"line-{i}",
                    "old": old,
                    "new": new,
                    "category": "science",
                    "severity": "major",
                    "reason": "Update the estimate or its evidence link.",
                    "evidence": {
                        "source": "log",
                        "quote": self.log.read_text(encoding="utf-8").splitlines()[row["line"] - 1],
                    },
                }
            )
        return fixes

    def rebuild(self):
        source = self.work / "refine/round_2"
        packet = self.root / "handoff"
        packet.mkdir()
        # Hand off only source files. No producer PDF or auxiliary files.
        for path in source.iterdir():
            if path.suffix in {".cls", ".bst", ".bib", ".sty"} or path.name in {
                "final_refined_paper.tex",
                "decisions.json",
            }:
                shutil.copy(path, packet)
        for folder in ("figures", "sources"):
            shutil.copytree(source / folder, packet / folder)
        for name in ("observations.csv", "correction.csv", "corrected/values.json"):
            shutil.copy(self.root / name, packet)
        shutil.copy(self.study / "figures/plot_velocity.py", packet)
        shutil.copy(self.app / "templates/aastex7/AASTeX7_LICENSE", packet)
        shutil.copy(self.work / "materials.json", packet)
        save(packet / "manifest.json", {"schemaVersion": 1, "files": inventory(packet)})
        return rebuild(packet, self.root / "reader")


def inventory(folder):
    return {
        str(p.relative_to(folder)): digest(p)
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p != folder / "manifest.json"
    }


def rebuild(packet, reader):
    """Second-reader procedure. Run only on a trusted, inspected source packet."""
    if packet.is_symlink() or any(p.is_symlink() for p in packet.rglob("*")):
        raise ValueError("Handoff must be self-contained")
    for path in packet.rglob("*"):
        if (
            path.suffix in {".aux", ".bbl", ".blg", ".log", ".pdf"}
            and path != packet / "figures/velocity.pdf"
        ):
            raise ValueError("Build products in source packet")
    data = read(packet / "manifest.json")
    if data.get("schemaVersion") != 1 or inventory(packet) != data.get("files"):
        raise ValueError("Handoff files changed or missing")
    shutil.copytree(packet, reader)
    job = "final_refined_paper"
    env = os.environ.copy()
    for key in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS"):
        env.pop(key, None)
    latex = [
        "pdflatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-no-shell-escape",
        job + ".tex",
    ]
    with (reader / "build.log").open("w") as stream:
        for cmd in [latex, ["bibtex", job], latex, latex]:
            subprocess.run(
                cmd,
                cwd=reader,
                env=env,
                check=True,
                timeout=90,
                stdout=stream,
                stdin=subprocess.DEVNULL,
                stderr=subprocess.STDOUT,
            )
    text = " ".join(command("pdftotext", job + ".pdf", "-", cwd=reader).split())
    log = (reader / (job + ".log")).read_text(encoding="utf-8", errors="replace")
    aux = (reader / (job + ".aux")).read_text(encoding="utf-8")
    biblog = (reader / (job + ".blg")).read_text(encoding="utf-8", errors="replace")
    unresolved = [
        line
        for line in log.splitlines()
        if "undefined" in line.lower()
        or "multiply defined" in line.lower()
        or "may have changed" in line.lower()
    ]
    unresolved += [line for line in biblog.splitlines() if "didn't find a database entry" in line]
    entries = [k for k in ("Calibration", "Control") if "\\bibcite{" + k + "}" in aux]
    (registered,) = read(reader / "figures/info.json")
    plot_hash = digest(reader / "figures/velocity.pdf")
    if (
        plot_hash != registered["sha256"]
        or digest(reader / "plot_velocity.py") != registered["inputs"]["script"]["sha256"]
        or digest(reader / "values.json") != registered["inputs"]["values"]["sha256"]
        or digest(reader / "sources/log.md") != registered["inputs"]["data"]["sha256"]
    ):
        raise ValueError("Stale plot, log or panel values")
    (record,) = [
        m
        for m in read(reader / "materials.json")["measurements"]
        if m["method"] == "Drift correction"
    ]
    line = (reader / "sources/log.md").read_text(encoding="utf-8").splitlines()[record["line"] - 1]
    files = {
        name: (reader / name).read_text(encoding="utf-8")
        for name in ("observations.csv", "correction.csv")
    }
    value, error = reduce_visits(files, True)["Residual"]
    expected = f"| Velocity shift | Drift correction | {value} | m/s | Target | {error} | standard error | current |"
    claim = (
        f"% {record['id']}\nVelocity shift & Target & Drift correction & ${value} "
        + r"\pm "
        + error
        + "$ m/s"
    )
    tex = reader / (job + ".tex")
    decisions = read(reader / "decisions.json")
    if (
        line != expected
        or claim not in tex.read_text(encoding="utf-8")
        or [record["value"], record["uncertainty"]] != [value, error]
        or digest(tex) != decisions["output_sha256"]
        or f"{value} ± {error} m/s" not in text.replace("−", "-")
    ):
        raise ValueError("Claim cannot be traced from PDF to corrected exposures")
    summary = {
        "entries": entries,
        "unresolved": unresolved,
        "plot_sha256": plot_hash,
        "figure_in_log": "velocity.pdf" in log,
        "text": text,
        "trace": {"id": record["id"], "line": record["line"], "source": line},
        "questions": decisions["open_questions"],
    }
    save(reader / "rebuild.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--app", type=Path)
    group.add_argument("--rebuild", type=Path, help="Trusted handoff to compile")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.rebuild:
        report = rebuild(args.rebuild, args.out)
        print(
            "Resolved",
            report["entries"],
            "Trace",
            report["trace"],
            "Questions",
            report["questions"],
        )
        return int(
            bool(report["unresolved"]) or len(report["entries"]) != 2 or not report["figure_in_log"]
        )
    trial = Trial(args.app, args.out)
    artifact = trial.run()
    save(trial.root / "candidate.json", artifact)
    print("Saved", trial.root / "candidate.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
