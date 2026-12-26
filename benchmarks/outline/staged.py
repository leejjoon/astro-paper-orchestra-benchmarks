"""Compare a staged suite with a v2 suite or per-model matches from an effort sweep."""

import argparse
import os
from pathlib import Path

from .protocol import EFFORTS
from .report import load_results, median_field, require, summary, write_csv


def paired_rows(baseline, staged):
    spec, after = load_results(staged)
    require(spec.get("staged"), staged)
    by_case = {(r["model"], r["trial"]): r for r in after}
    efforts = {r["effort"] for r in after}
    require(efforts <= set(EFFORTS), staged)
    sweep = not (baseline / "suite.json").exists()
    folders = [baseline / level for level in sorted(efforts)] if sweep else [baseline]
    before = {}
    runs = {r["run_id"] for r in after}
    worker = None
    for folder in folders:
        base, rows = load_results(folder, partial=sweep)
        worker = worker or base["worker"]
        require(not base.get("staged") and base["worker"] == worker, folder)
        for key in (
            "provider",
            "backend",
            "inputs",
            "models",
            "max_tokens",
            "stream",
            "idle_s",
            "total_s",
            "jobs",
        ):
            require(base[key] == spec[key], key)
        require(base.get("rates") == spec.get("rates"), "pricing and model settings")
        for r in rows:
            key = r["model"], r["trial"]
            if r["effort"] != by_case[key]["effort"]:
                continue
            require(key not in before and r["run_id"] not in runs, key)
            require(r["wire_effort"] == r["effort"], key)
            before[key] = r
            runs.add(r["run_id"])
    require(before.keys() == by_case.keys(), "v2 model, effort and trial coverage")
    return [(before[k], v) for k, v in by_case.items()]


def compare(baseline, staged):
    pairs = paired_rows(baseline, staged)
    fields = (
        "run_id",
        "outcome",
        "published",
        "science",
        "strict",
        "warning_count",
        "citation_flag_count",
        "calls",
        "chargedNanos",
        "inputTokens",
        "outputTokens",
        "durationMs",
        "run_ms",
    )
    trials = []
    for a, b in pairs:
        trial = {k: b[k] for k in ("model", "trial", "effort")}
        for version, row in (("v2", a), ("v3", b)):
            trial.update({f"{version}_{k}": row.get(k) for k in fields})
        trials.append(trial)
    write_csv(staged / "paired.csv", list(trials[0]), trials)
    totals = []
    for version, group in zip(("v2", "v3"), zip(*pairs, strict=True), strict=True):
        stats = summary(group)
        result = {
            "worker": version,
            "attempts": len(group),
            "calls": sum(r["calls"] for r in group),
        }
        for key in (
            "published",
            "science",
            "strict",
            "strict_without_flags",
            "capped",
            "rejected",
            "timeouts",
            "usage_missing",
        ):
            result[key] = sum(s[key] for s in stats)
        for key in ("inputTokens", "outputTokens"):
            result[key] = sum(stage[key] or 0 for r in group for stage in r.get("stages", [r]))
        if "chargedNanos" in group[0]:
            result["chargedUsd"] = sum(r["chargedNanos"] for r in group) / 1_000_000_000
        result["median_provider_ms"] = median_field(group, "durationMs")
        result["median_run_ms"] = median_field(group, "run_ms")
        totals.append(result)
        print(result)
    write_csv(staged / "paired-summary.csv", list(totals[0]), totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("staged", type=Path)
    os.umask(0o077)
    args = parser.parse_args()
    compare(args.baseline, args.staged)
