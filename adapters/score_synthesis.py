"""Prepare blinded synthesis reviews or replay their scores offline."""

import argparse
import json
from collections import Counter
from pathlib import Path

from adapters.literature import revision
from adapters.scicollab.attribution import SCHEMAS, tasks
from benchmarks.__main__ import fingerprint
from benchmarks.related_work.cases import TEMPLATE, encode
from benchmarks.related_work.library import LIBRARIES, SELECTIONS, eligible
from benchmarks.related_work.synthesis import PROMPTS, SynthesisSuite, adjudicate, validate


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def packet(job, item, folder, model):
    role, name, digest, prompt, sources = job
    request = item["request"]
    reply = item["reply"] or {}
    if (
        item["role"] != role
        or item["case"] != name
        or item["inputs_sha256"] != digest
        or request["messages"] != prompt
        or request["responseSchema"] != SCHEMAS[role]
        or request["runId"] != folder
        or (reply and reply["model"] != model)
    ):
        raise ValueError("Saved writer request or model does not match this experiment")
    result = {
        "status": item["status"],
        "seconds": item["seconds"],
        "usage": {k: reply.get(k) for k in ("inputTokens", "outputTokens", "costNanos")},
    }
    if item["status"] != "COMPLETED":
        return result, None
    draft = reply.get("json")
    try:
        validate(draft)
    except ValueError:
        result["status"] = "malformed"
        return result, None
    # Identical drafts on identical evidence get one reading, counted once per attempt.
    blind = {
        "draft": draft,
        "passages": sources,
        "brief": SynthesisSuite().inputs(name)["guidelines.md"],
    }
    result["review_id"] = fingerprint(blind)[:16]
    return result, blind


def collect_saved(app, root, *, rescore=False):
    manifest = read(root / "manifest.json")
    if manifest.get("suite") != "synthesis" or manifest["version"] not in (
        1,
        SynthesisSuite.version,
    ):
        raise ValueError("Unsupported synthesis run")
    if not rescore and (
        manifest["version"] != SynthesisSuite.version or manifest["application"] != revision(app)
    ):
        raise ValueError("Expected matching synthesis and application revisions")
    jobs = list(tasks(app, "synthesis"))
    attempts, blinded = {}, {}
    for i, model in enumerate(manifest["models"], 1):
        folder = f"m{i}"
        attempts[folder] = {}
        for job in jobs:
            name = job[1]
            path = root / folder / f"writer-{name}.json"
            if not path.exists():
                attempts[folder][name] = {"status": "missing"}
                continue
            result, blind = packet(job, read(path), folder, model["model"])
            attempts[folder][name] = result
            if blind:
                blinded[result["review_id"]] = blind
    return attempts, dict(sorted(blinded.items()))


def prepare(root, blinded):
    (root / "blinded.json").write_text(encode({"questions": PROMPTS, "openings": blinded}))
    template = {key: {"ratings": dict.fromkeys(PROMPTS), "note": ""} for key in blinded}
    (root / "ratings-template.json").write_text(encode(template))
    print(len(blinded), "distinct openings for review")


def paired(records):
    summary = Counter()
    for topic in LIBRARIES:
        pair = [records[name] for name, (study, _) in SELECTIONS.items() if study == topic]
        if not all("review" in r for r in pair):
            summary["incomplete_pairs"] += 1
        else:
            summary["complete_pairs"] += 1
            summary["correct_pairs"] += all(r["review"]["comparison"] for r in pair)
    return summary


def score(attempts, blinded, judgments):
    from methods.literature_claims import render

    if set(blinded) != set(judgments):
        raise ValueError("Review IDs must match the saved drafts and evidence exactly")
    suite = SynthesisSuite()
    results = {}
    for model, records in attempts.items():
        counts = Counter()
        for name, item in records.items():
            counts[item["status"]] += 1
            if "review_id" not in item:
                continue
            rid = item["review_id"]
            blind = blinded[rid]
            draft = blind["draft"]
            judgment = judgments[rid]
            if not isinstance(judgment["note"], str) or not judgment["note"].strip():
                raise ValueError("Record a reason for each review")
            evaluation = suite.evaluate(name, draft)
            item.update(adjudicate(evaluation, judgment["ratings"]))
            item["note"] = judgment["note"]
            item["evaluation"] = evaluation
            papers, _ = eligible(suite.inputs(name))
            _, report = render(TEMPLATE, draft, blind["passages"], papers)
            item["render"] = report
            counts["render_ready"] += report["ready"]
            counts["automatic"] += evaluation["strict"]
            counts["scientific"] += item["scientific"]
            counts["combined"] += item["combined"]
            counts.update(item["review"])
        counts.update(paired(records))
        results[model] = {"summary": counts, "cases": records}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument(
        "--rescore-to", type=Path, help="Replay saved ratings with current checks into a new file"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--ratings", type=Path)
    args = parser.parse_args()
    if args.rescore_to and args.prepare:
        parser.error("--rescore-to requires --ratings")
    attempts, blinded = collect_saved(args.app, args.run, rescore=bool(args.rescore_to))
    if args.prepare:
        prepare(args.run, blinded)
        return
    results = score(attempts, blinded, read(args.ratings))
    if args.rescore_to:
        replay = {
            "collection": read(args.run / "manifest.json"),
            "version": SynthesisSuite.version,
            "application": revision(args.app),
            "benchmark": revision(Path.cwd()),
            "results": results,
        }
        with args.rescore_to.open("x", encoding="utf-8") as output:
            output.write(encode(replay))
    else:
        (args.run / "scores.json").write_text(encode(results))
    for key, result in results.items():
        print(key, dict(result["summary"]))


if __name__ == "__main__":
    main()
