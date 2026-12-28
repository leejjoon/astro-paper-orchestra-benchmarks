"""Rebuild cached full reads from saved answers, offline, and score the original checks."""

import argparse
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

from adapters.literature import revision
from adapters.verification import SCHEMA, index, jobs, verify
from benchmarks.related_work.cases import encode
from benchmarks.verification.suite import VerificationSuite, compare, signals


def read(path):
    return json.loads(path.read_text())


def replay(folder, model, cases, usage):
    """Never touch the original cache. Even cached results must reproduce exactly."""
    from citations import CitationChecker, Corpus

    calls = 0

    def answer(prompt):
        nonlocal calls
        calls += 1
        item = read(folder / f"call-{calls:03}.json")
        request = item["request"]
        reply = item["reply"] or {}
        if (
            request["messages"] != [{"role": "user", "content": prompt}]
            or request["responseSchema"] != SCHEMA
            or request["runId"] != folder.name
            or request["callId"] != f"check-{calls}"
            or (reply and reply["model"] != model)
        ):
            raise ValueError("Mismatched replay request or response")
        usage["calls"] += 1
        usage[item["status"]] += 1
        for field in ("inputTokens", "outputTokens", "costNanos"):
            usage[field] += reply.get(field, 0)
        return reply["json"] if item["status"] == "COMPLETED" else None

    outputs = {}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        index(path, next(iter(cases.values())))
        with Corpus(tmp) as corpus:
            checker = CitationChecker(corpus, answer, model, path / "cache.json")
            for name, files in cases.items():
                result = verify(checker, files)
                if result != read(folder / f"{name}.json"):
                    raise ValueError(f"Saved report differs from replay for {name}")
                outputs[name] = result
                usage["citations"] += len(result["citecheck"])
                usage["cached"] += sum(bool(r.get("cached")) for r in result["citecheck"])
    if calls != len(list(folder.glob("call-*.json"))):
        raise ValueError("Unexpected extra records")
    return outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("app", "run"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--synthesis", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.app.resolve()))
    manifest = read(args.run / "manifest.json")
    suite = VerificationSuite()
    groups = jobs(args.synthesis)
    if (
        manifest["application"] != revision(args.app)
        or manifest["version"] != suite.version
        or manifest["groups"] != {name: list(g) for name, g in groups.items()}
    ):
        raise ValueError("Replay with the original application and trial set")
    usage = Counter()
    fixed, synthesis = {}, {}
    for topic, cases in groups.items():
        results = replay(args.run / topic, manifest["model"], cases, usage)
        for name, result in results.items():
            if name in suite.cases():
                fixed[name] = suite.evaluate(name, result)
            else:
                synthesis[name] = signals(cases[name], result)
    out = {"usage": usage, "fixed": fixed, "synthesis": synthesis, **compare(fixed)}
    (args.run / "scores.json").write_text(encode(out))
    print(dict(usage))
    print(dict(out["counts"]))


if __name__ == "__main__":
    main()
