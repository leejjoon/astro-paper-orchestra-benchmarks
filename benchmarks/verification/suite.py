"""Line-level and paired scoring for the two existing manuscript checks."""

import re
from collections import Counter

from benchmarks.__main__ import fingerprint
from benchmarks.related_work.suite import TRIALS

from .materials import CONTROLS, fixed

NEGATIVE = {"partially_supported", "not_supported"}
UNCHECKED = {"no_fulltext", "model_gave_no_verdict", "needs_full_read", "quote_not_found"}
VALID = NEGATIVE | UNCHECKED | {"supported", "names_only"}


def prose(files):
    return {
        i: s
        for i, s in enumerate(files["draft.tex"].splitlines(), 1)
        if s and not s.startswith("\\")
    }


def signals(files, artifact):
    """Keep number hints and unavailable decisions distinct from support verdicts."""
    lines = prose(files)
    expected = Counter(
        (line, key)
        for line, text in lines.items()
        for keys in re.findall(r"\\citep\{([^}]+)\}", text)
        for key in keys.split(",")
    )
    seen = Counter()
    if artifact["inputs_sha256"] != fingerprint(files):
        raise ValueError("Verification input mismatch")
    if not all(isinstance(artifact[k], list) for k in ("factcheck", "citecheck")):
        raise ValueError("Expected lists of findings and citation verdicts")
    facts, cites, hints, pending = [], [], [], []
    for item in artifact["factcheck"]:
        line, number = item["line"], item["number"]
        if (
            type(line) is not int
            or line not in lines
            or not isinstance(number, str)
            or not re.fullmatch(r"[-+]?\d+(?:\.\d+)?", number)
            or not re.search(r"(?<![\d.])" + re.escape(number) + r"(?!\d|\.\d)", lines[line])
        ):
            raise ValueError("Invalid number finding")
        facts.append((line, number))
    for row in artifact["citecheck"]:
        key = (row["line"], row["key"])
        verdict = row["verdict"]
        if type(row["line"]) is not int or verdict not in VALID:
            raise ValueError("Invalid citation verdict")
        seen[key] += 1
        if verdict in NEGATIVE:
            cites.append(key)
        if verdict in UNCHECKED:
            pending.append(key)
        if row.get("numbers_not_in_paper"):
            hints.append(key)
    if seen != expected:
        raise ValueError("Expected one verdict per citation occurrence and key")
    return {"fact": facts, "cite": cites, "hint": hints, "pending": pending}


def target(case, files):
    if case in CONTROLS:
        return list(prose(files))[2]
    trial = TRIALS[case]
    if trial.accept or trial.omission:
        return None
    return list(prose(files))[trial.row - 1]


def localized(case, line, signal, items):
    if signal == "cite" and case == "velocity-excluded":
        # Exclusion is a library policy. The excluded report supports this statement.
        return False
    return any(
        i == line and (signal != "cite" or case != "velocity-group" or value == "Method")
        for i, value in items
    )


class VerificationSuite:
    version = 1

    def cases(self):
        return tuple(TRIALS) + tuple(CONTROLS)

    def inputs(self, case):
        return fixed(case)

    def evaluate(self, case, artifact):
        files = self.inputs(case)
        try:
            found = signals(files, artifact)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("Malformed verification record") from exc
        line = target(case, files)
        valid = case in TRIALS and TRIALS[case].accept
        alerts = {i for i, _ in found["fact"] + found["cite"]}
        hit = any(localized(case, line, kind, found[kind]) for kind in ("fact", "cite"))
        checks = {
            "complete": not found["pending"],
            "decision": not alerts if valid else hit,
            "no_other_lines": alerts <= ({line} if line else set()),
        }
        return {
            "strict": all(checks.values()),
            "checks": checks,
            "target": line,
            "supported": valid,
            "signals": found,
        }


def compare(results):
    """Compare an alert to the unchanged control at the same manuscript line."""
    summary = Counter()
    paired = {}
    for case, r in results.items():
        if case in CONTROLS:
            continue
        observed = r["signals"]
        if r["supported"]:
            for signal, items in observed.items():
                summary["valid_with_" + signal] += bool(items)
            summary["valid_with_either"] += bool(observed["fact"] or observed["cite"])
            continue
        base = results[TRIALS[case].study]["signals"]
        row = {}
        for kind in ("fact", "cite", "hint"):
            matches = observed[kind]
            fresh = [entry for entry in matches if entry not in base[kind]]
            row[kind] = localized(case, r["target"], kind, fresh)
            row["raw_" + kind] = localized(case, r["target"], kind, matches)
        row["both"] = row["fact"] and row["cite"]
        row["either"] = row["fact"] or row["cite"]
        row["including_hint"] = row["either"] or row["hint"]
        row["pending_target"] = any(i == r["target"] for i, _ in observed["pending"])
        paired[case] = row
        summary.update(row)
    return {"counts": summary, "pairs": paired}
