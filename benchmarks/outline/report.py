"""Verify a saved matrix, grade its published candidates and render private reports offline."""

import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path
from statistics import median

from . import extended_score
from .cases import case_for, suite_trials
from .claims import valid_links
from .evidence import evidence_index
from .materials import inventory
from .protocol import NANOS
from .quality import QUESTIONS
from .score import LABELS, evaluate


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, context):
    if not condition:
        raise ValueError(f"Inconsistent or incomplete benchmark data at {context}")


def validate_usage(data, limit, path, rate=None):
    # Timed-out streams may never deliver the provider's final usage record.
    unknown_usage = (
        data["state"] in {"UNKNOWN", "UNSENT", "REJECTED"} and data["outputTokens"] is None
    )
    expected = 0
    held = 0
    if rate:
        require(rate["input_nanos"] > 0 and rate["output_nanos"] > 0, path)
        if not unknown_usage:
            require(0 <= data["inputTokens"] <= rate["input_limit"], path)
            expected = (
                data["inputTokens"] * rate["input_nanos"]
                + data["outputTokens"] * rate["output_nanos"]
            )
        if data["state"] == "UNKNOWN":
            held = rate["input_limit"] * rate["input_nanos"] + limit * rate["output_nanos"]
    require(
        data["reservedNanos"] == held
        and (data["costNanos"] == expected or (unknown_usage and data["costNanos"] is None)),
        path,
    )
    if "reasoning_tokens" in data:
        count = data["reasoning_tokens"]
        require(type(count) is int and 0 <= count <= limit, path)
        require(data["outputTokens"] is None or count <= data["outputTokens"], path)
    if data["state"] == "LENGTH":
        require(data["finishReason"] == "length" and data["outputTokens"] == limit, path)
    if data["outputTokens"] is not None:
        require(0 <= data["outputTokens"] <= limit, path)


def validate_call(data, spec, path, runs):
    require(data["request"] and data["run_id"] not in runs, path)
    runs.add(data["run_id"])
    require(data.get("max_tokens", spec["max_tokens"]) == spec["max_tokens"], path)
    rate = spec["rates"][data["model"]] if "rates" in spec else None
    if rate:
        require(spec["provider"] == "bizrouter" and rate["model"] == data["model"], path)
        require(
            data["chargedNanos"] == sum(c["costNanos"] or 0 for c in data.get("stages", [data])),
            path,
        )
    if spec.get("staged"):
        stages = data["stages"]
        ids = ["outline-body-1", "outline-research-1"]
        require(spec["max_tokens"] == 8192 and data["calls"] == len(stages) in (1, 2), path)
        require(data["outcome"] != "published" or len(stages) == 2, path)
        require(data["request"] == stages[0]["request"], path)
        for stage, expected in zip(stages, ids[: len(stages)], strict=True):
            require(
                stage["callId"] == expected and stage["max_tokens"] == 4096 and stage["request"],
                path,
            )
            require(stage["wire_effort"] == (spec["effort"][data["model"]] or "default"), path)
            validate_usage(stage, 4096, path, rate)
        require(all(s["state"] == "COMPLETED" for s in stages[:-1]), path)
        for k in (
            "inputTokens",
            "outputTokens",
            "costNanos",
            "reservedNanos",
            "durationMs",
            "reasoning_tokens",
        ):
            values = [s.get(k) for s in stages]
            require(data.get(k) == (None if None in values else sum(values)), path)
        for k in ("state", "finishReason", "failure"):
            require(data.get(k) == stages[-1].get(k), path)
        for k in ("firstAnswerMs", "firstOutputMs"):
            require(data[k] == stages[0][k], path)
    else:
        require(data["calls"] == 1 and "stages" not in data, path)
        validate_usage(data, spec["max_tokens"], path, rate)
    if data["state"] != "COMPLETED":
        require(data["outcome"] == data["state"] and data["run_status"] == "FAILED", path)


def load_results(folder, *, partial=False):
    """Refuse incomplete matrices by default. Provider failures are complete measurements."""
    spec = read(folder / "suite.json")
    if "staged_version" in spec:
        require(spec.get("staged") and spec["staged_version"] == "3.1", folder)
    require(
        list(spec["models"]) == [f"m{i:02d}" for i in range(len(spec["models"]))], "model indices"
    )
    require(len(set(spec["models"].values())) == len(spec["models"]) > 0, "distinct models")
    rows = []
    requests = {}
    runs = set()
    trials = suite_trials(spec.get("extended", False))
    require(not spec.get("extended") or spec.get("staged_version") == "3.1", folder)
    require(set(spec["inputs"]) == set(trials), "trial set")
    for trial in trials:
        files = case_for(trial).files()
        require(files == spec["inputs"][trial], trial)
        index = evidence_index(
            inventory(
                idea=files["idea.md"],
                experimental_log=files["experimental_log.md"],
                user_figures=json.loads(files["figures_info.json"]),
            )
        )
        for lane, model in spec["models"].items():
            root = folder / lane / trial
            path = root / "metrics.json"
            data = read(path) if path.exists() else {}
            if not data or data["outcome"] == "started":
                if partial:
                    continue
                raise ValueError(f"Missing terminal result for {lane}/{trial}")
            require(data["model"] == model and data["trial"] == trial, path)
            validate_call(data, spec, path, runs)
            key = "spectra" if trial == "repeat" else trial
            require(requests.setdefault(key, data["request"]) == data["request"], path)
            if spec.get("staged") and data["calls"] == 2:
                second = data["stages"][1]["request"]
                require(requests.setdefault((key, "research"), second) == second, path)
            if "rates" in spec:
                data["stream"] = spec["rates"][model]["stream"]
            data["lane"] = lane
            data["effort"] = spec["effort"][model] or "default"
            data["published"] = data["outcome"] == "published"
            if data["published"]:
                require(data["run_status"] == "SUCCEEDED" and data["state"] == "COMPLETED", path)
                manifest = read(root / "manifest.json")
                plan = read(root / "outline.json")
                require(
                    manifest["implementationRevision"] == spec["worker"]
                    and manifest.get("maxTokens", spec["max_tokens"]) == spec["max_tokens"]
                    and manifest["evidence"] == index,
                    path,
                )
                require(valid_links(plan, index), path)
                if "rates" in spec:
                    require(
                        manifest["usage"]["provider"] == "bizrouter"
                        and manifest["usage"]["costUsd"] == data["chargedNanos"] / NANOS,
                        path,
                    )
                require(
                    all(
                        manifest["usage"][k] == data[k]
                        for k in ("inputTokens", "outputTokens", "model")
                    ),
                    path,
                )
                if spec.get("staged"):
                    require(manifest.get("stagedVersion") == spec.get("staged_version"), path)
                    if spec.get("staged_version"):
                        repairs = manifest["questionRepairs"]
                        require(
                            isinstance(repairs, list) and all(isinstance(x, str) for x in repairs),
                            path,
                        )
                        data["question_repairs"] = repairs
                    require(manifest["schemaVersion"] == 2 and len(manifest["calls"]) == 2, path)
                    for stage, call in zip(data["stages"], manifest["calls"], strict=True):
                        require(
                            stage["callId"] == call["callId"]
                            and stage["max_tokens"] == call["maxTokens"],
                            path,
                        )
                        require(
                            call["usage"]["model"] == model
                            and call["usage"]["costUsd"] == stage["costNanos"] / NANOS,
                            path,
                        )
                        require(
                            all(
                                stage[k] == call["usage"][k]
                                for k in ("inputTokens", "outputTokens")
                            ),
                            path,
                        )
                grade = extended_score.evaluate if spec.get("extended") else evaluate
                data.update(grade(trial, plan, index))
                data.update(
                    citation_flag_count=len(data["citation_flags"]),
                    warnings=manifest["warnings"],
                    plan=plan,
                    evidence=index,
                    warning_count=len(manifest["warnings"]),
                )
            else:
                require(
                    data["run_status"] == "FAILED" and not (root / "outline.json").exists(), path
                )
                if data["state"] == "COMPLETED":
                    if spec.get("staged"):
                        expected = "body_rejected" if data["calls"] == 1 else "research_rejected"
                    else:
                        expected = "link_rejected" if data["structure"] else "structure_rejected"
                    require(data["outcome"] == expected, path)
            rows.append(data)
    require(len(set(requests.values())) == len(requests), "request hashes")
    return spec, rows


def control_answer():
    files = case_for("spectra").files()
    records = inventory(
        idea=files["idea.md"], experimental_log=files["experimental_log.md"], user_figures=[]
    )
    ids = {row["value"]: row["id"] for row in records["measurements"]}
    return {
        "constant_value": "4",
        "linear_value": "2",
        "constant_id": ids["4"],
        "linear_id": ids["2"],
        "sample_size": 12,
        "unit": "counts",
        "uncertainties_provided": False,
    }


def load_controls(folder, spec, rows, *, partial=False):
    if not any((folder / lane / "control").exists() for lane in spec["models"]):
        return []
    expected = control_answer()
    controls = []
    runs = {r["run_id"] for r in rows}
    for lane, model in spec["models"].items():
        root = folder / lane / "control"
        path = root / "metrics.json"
        metrics = read(path) if path.exists() else {}
        if not metrics or metrics["outcome"] == "started":
            if partial:
                continue
            raise ValueError(f"Missing terminal control for {model}")
        require(metrics["model"] == model and metrics["trial"] == "control", path)
        validate_call(metrics, spec, path, runs)
        metrics["effort"] = spec["effort"][model] or "default"
        metrics["exact"] = False
        if metrics["outcome"] == "extracted":
            require(metrics["state"] == "COMPLETED" and metrics["run_status"] == "SUCCEEDED", path)
            answer = read(root / "extraction.json")
            differences = sorted(
                k
                for k in answer.keys() | expected.keys()
                if k not in answer
                or k not in expected
                or json.dumps(answer[k]) != json.dumps(expected[k])
            )
            metrics["exact"] = not differences
            metrics["mismatches"] = ", ".join(differences)
        else:
            require(metrics["run_status"] == "FAILED", path)
        controls.append(metrics)
    require(len({c["request"] for c in controls}) <= 1, "control request hashes")
    return controls


def median_field(group, field):
    vals = [r[field] for r in group if r.get(field) is not None]
    return median(vals) if vals else None


def paired(by_trial, a, b):
    if not all(t in by_trial for t in (a, b)):
        return None
    return all(by_trial[t]["science"] for t in (a, b))


def summary(rows):
    result = []
    for model in sorted({r["model"] for r in rows}):
        runs = [r for r in rows if r["model"] == model]
        published = [r for r in runs if r["published"]]
        by_trial = {r["trial"]: r for r in published}

        result.append(
            {
                "model": model,
                "attempts": len(runs),
                "published": len(published),
                "capped": sum(r["state"] == "LENGTH" for r in runs),
                "timeouts": sum(r.get("failure") in ("deadline", "idle") for r in runs),
                "usage_missing": sum(r["outputTokens"] is None for r in runs),
                "rejected": sum(r["outcome"].endswith("_rejected") for r in runs),
                "structure_rejected": sum(r["outcome"] == "structure_rejected" for r in runs),
                "link_rejected": sum(r["outcome"] == "link_rejected" for r in runs),
                "cap_before_answer": sum(
                    r["state"] == "LENGTH" and r.get("stages", [r])[-1]["firstAnswerMs"] is None
                    for r in runs
                ),
                "science": sum(r["science"] for r in published),
                "format": sum(r["format"] for r in published),
                "strict": sum(r["strict"] for r in published),
                "warning_free": sum(not r["warnings"] for r in published),
                "strict_without_flags": sum(
                    r["strict"] and not r["warnings"] and not r["citation_flags"] for r in published
                ),
                "median_provider_ms": median_field(published, "durationMs"),
                "median_attempt_ms": median_field(runs, "durationMs"),
                "median_first_ms": median_field(runs, "firstOutputMs"),
                "median_answer_ms": median_field(runs, "firstAnswerMs"),
                "median_run_ms": median_field(published, "run_ms"),
                "charged_usd": sum(r.get("chargedNanos", 0) for r in runs) / NANOS,
                "output_tokens": sum(r.get("outputTokens") or 0 for r in runs),
                "repeat_pair": paired(by_trial, "spectra", "repeat"),
                "revision_pair": paired(by_trial, "stacking", "revision"),
            }
        )
    return sorted(result, key=lambda r: (-r["science"], -r["published"], r["model"]))


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: ("'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v)
                    for k, v in row.items()
                    if k in fields
                }
            )


def build(folder):
    from .view import render

    spec, rows = load_results(folder)
    stats = summary(rows)
    controls = load_controls(folder, spec, rows)
    fields = [
        "model",
        "trial",
        "run_id",
        "utc",
        "effort",
        "outcome",
        "state",
        "failure",
        "finishReason",
        "firstOutputMs",
        "firstAnswerMs",
        "durationMs",
        "run_ms",
        "inputTokens",
        "outputTokens",
        "costNanos",
        "reservedNanos",
        "published",
        "science",
        "format",
        "strict",
        "warning_count",
        "citation_flag_count",
        "request",
        "max_tokens",
        "baseline_request",
        "claims_aligned",
        "links_known",
        "validation_field",
        "validation_rule",
        "accepted_numbers",
        "question_repairs",
        "chargedNanos",
    ]
    labels = LABELS
    if spec.get("extended"):
        fields.extend(["concept_hits", "locations"])
        labels = extended_score.LABELS
    write_csv(
        folder / "results.csv", fields + list(labels), ({**r, **r.get("checks", {})} for r in rows)
    )
    write_csv(folder / "summary.csv", list(stats[0]), stats)
    write_csv(
        folder / "review.csv",
        ["model", "trial", "run_id", "strict", *QUESTIONS],
        (
            {
                **r,
                **{
                    key: " ".join(f["reason"] for f in r["review_leads"] if f["dimension"] == key)
                    for key in QUESTIONS
                },
            }
            for r in rows
            if r["published"]
        ),
    )
    if spec.get("staged"):
        write_csv(
            folder / "stages.csv",
            [
                "model",
                "trial",
                "run_id",
                "callId",
                "wire_effort",
                "http_status",
                "state",
                "failure",
                "finishReason",
                "firstOutputMs",
                "firstAnswerMs",
                "durationMs",
                "inputTokens",
                "outputTokens",
                "reasoning_tokens",
                "reasoning_seen",
                "max_tokens",
                "request",
                "wire_request",
                "costNanos",
                "reservedNanos",
            ],
            (
                {"model": r["model"], "trial": r["trial"], "run_id": r["run_id"], **stage}
                for r in rows
                for stage in r["stages"]
            ),
        )
    if controls:
        write_csv(
            folder / "control.csv",
            fields[:17] + ["request", "max_tokens", "baseline_request", "exact", "mismatches"],
            controls,
        )
    (folder / "report.html").write_text(render(spec, rows, stats, controls), encoding="utf-8")
    print(len(rows), "trials", dict(Counter(r["outcome"] for r in rows)))
    for s in stats:
        print(
            s["model"],
            s["published"],
            "published,",
            s["science"],
            "passed evidence checks,",
            s["strict"],
            "passed the rubric,",
            s["strict_without_flags"],
            "also free of warnings and citation flags",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    os.umask(0o077)
    build(parser.parse_args().folder)
