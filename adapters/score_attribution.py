"""Offline comparison of saved writer drafts, model reviews and rule decisions."""

import argparse
import json
from collections import Counter
from pathlib import Path

from adapters.literature import revision
from adapters.scicollab.attribution import PAPERS, SCHEMAS, tasks
from benchmarks.__main__ import fingerprint
from benchmarks.related_work.cases import encode
from benchmarks.related_work.suite import TRIALS, AttributionSuite, rows


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def baseline(directory, application):
    report = read(directory / "report.json")
    suite = AttributionSuite()
    if (
        report["suite"] != "related-work.attribution"
        or report["version"] != suite.version
        or report["application"] != application
        or report["model_calls"] != 0
    ):
        raise ValueError("Incompatible baseline")
    results = {}
    for name in suite.cases():
        record = report["cases"][name]
        artifact = read(directory / name / "candidate.json")
        actual = suite.evaluate(name, artifact)
        if (
            record["inputs_sha256"] != fingerprint(suite.inputs(name))
            or actual != record["evaluation"]
            or not actual["checks"]["source_records"]
            or not actual["checks"]["proposals_unchanged"]
        ):
            raise ValueError(f"Baseline mismatch for {name}")
        results[name] = actual
    return results


def verdict(name, answer):
    """Check consistency and exact fault location separately from the binary decision."""
    trial = TRIALS[name]
    n = len(rows(json.loads(AttributionSuite().inputs(name)["claims.json"])))
    accepted = answer["decision"] == "accept"
    issues = answer["issues"]
    if (
        answer["decision"] not in ("accept", "withhold")
        or not isinstance(issues, list)
        or accepted != (not issues)
        or any(
            type(i["row"]) is not int
            or not 0 <= i["row"] <= n
            or not i["reason"].strip()
            or not i["passage_id"].strip()
            for i in issues
        )
    ):
        raise ValueError("Inconsistent decision or invalid issue")
    flagged = {i["row"] for i in issues}
    if trial.omission:
        localized = flagged == {0} and {i["passage_id"] for i in issues} == {trial.omission}
    elif trial.accept:
        localized = not issues
    else:
        localized = flagged == {trial.row}
    return {"accepted": accepted, "localized": localized}


def compare(rules, reviews):
    """Apply rules first. Only a draft passing the rules needs a model verdict."""
    counts = {k: Counter() for k in ("rules", "model", "hybrid")}
    for name, rule in rules.items():
        trial = TRIALS[name]
        allowed = rule["observed"] == "accept"
        review = reviews.get(name)
        for mode, count in counts.items():
            if mode == "rules" or (mode == "hybrid" and not allowed):
                accepted = allowed
                localized = rule["checks"]["localized"]
            elif review is None:
                count["unresolved"] += 1
                count["unresolved_supported" if trial.accept else "unresolved_fault"] += 1
                continue
            else:
                accepted = review["accepted"]
                localized = review["localized"]
            if trial.accept:
                count["kept" if accepted else "false_alarm"] += 1
            else:
                count["missed" if accepted else "caught"] += 1
                if allowed and not accepted:
                    count["additional"] += 1
                    count["additional_localized"] += localized
            count["correct"] += accepted == trial.accept
            count["correct_and_localized"] += accepted == trial.accept and localized
    return counts


def writer(files, sources, draft):
    from methods.literature_claims import render

    _, report = render(files["template.tex"], draft, sources, PAPERS)
    return writing_metrics(report, sources)


def writing_metrics(report, sources):
    linked = {ref for row in report["claims"] for ref in row["evidence_ids"]}
    return {
        "ready": report["ready"],
        "issues": report["issues"],
        "claims": report["claims"],
        "unused_passages": sorted(sources.keys() - linked),
        "verbatim_rows": [
            i
            for i, row in enumerate(report["claims"], 1)
            if any(
                row["text"].split() == sources[ref]["text"].split()
                for ref in row["evidence_ids"]
                if ref in sources
            )
        ],
    }


def score_model(directory, model, jobs, rules):
    usage = Counter()
    statuses = Counter()
    drafts, reviews = {}, {}
    for role, name, digest, prompt, sources in jobs:
        path = directory / f"{role}-{name}.json"
        if not path.exists():
            statuses[f"{role}-missing"] += 1
            continue
        item = read(path)
        reply = item["reply"] or {}
        if (
            item["role"] != role
            or item["case"] != name
            or item["inputs_sha256"] != digest
            or item["request"]["messages"] != prompt
            or item["request"]["responseSchema"] != SCHEMAS[role]
            or item["request"]["runId"] != directory.name
            or (reply and reply["model"] != model)
        ):
            raise ValueError(f"Input, schema or model mismatch for {name}")
        usage["calls"] += 1
        usage["seconds"] += item["seconds"]
        for key in ("inputTokens", "outputTokens", "costNanos"):
            usage[key] += reply.get(key, 0)
        status = item["status"]
        if status == "COMPLETED":
            try:
                if role == "writer":
                    drafts[name] = writer(AttributionSuite().inputs(name), sources, reply["json"])
                else:
                    reviews[name] = verdict(name, reply["json"])
            except (KeyError, TypeError, AttributeError, ValueError):
                status = "malformed"
        statuses[f"{role}-{status}"] += 1
    usage["seconds"] = round(usage["seconds"], 3)
    return {
        "usage": usage,
        "statuses": statuses,
        "drafts": drafts,
        "reviews": reviews,
        "decisions": compare(rules, reviews),
    }


def score(app, directory, control):
    manifest = read(directory / "manifest.json")
    if (
        manifest.get("suite", "attribution") != "attribution"
        or manifest["version"] != AttributionSuite.version
        or manifest["application"] != revision(app)
    ):
        raise ValueError("Use the same suite and application revision as collection")
    rules = baseline(control, manifest["application"])
    jobs = list(tasks(app))
    return {
        f"m{i}": score_model(directory / f"m{i}", m["model"], jobs, rules)
        for i, m in enumerate(manifest["models"], 1)
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("app", "run", "baseline"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    results = score(args.app, args.run, args.baseline)
    (args.run / "scores.json").write_text(encode(results))
    for key, result in results.items():
        print(key, dict(result["statuses"]), dict(result["usage"]))
        for mode, counts in result["decisions"].items():
            print(mode, dict(counts))


if __name__ == "__main__":
    main()
