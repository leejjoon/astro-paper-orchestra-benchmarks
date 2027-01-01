"""Independent checks for the fixed two-night source correction. No execution here."""

import hashlib
import re

from .. import fingerprint
from .experiment import inputs

# Hand-computed from the exposure sheet. The adapter never reads this key.
BEFORE = (("+7.30", "0.20"), ("+7.50", "0.20"), ("-0.20", "0.28"))
AFTER = (("+7.40", "0.20"), ("+7.50", "0.20"), ("-0.10", "0.28"))
LABELS = (
    ("Target", "Fixed calibration", "provisional"),
    ("Comparison", "Fixed calibration", "provisional"),
    ("Target", "Drift correction", "current"),
)
TONE = "We take positive velocities to indicate recession."
LIMIT = "These observations cannot exclude stellar variability."
QUALIFIED = "The corrected target shift is consistent with zero."


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def row_checks(record, expected):
    panels = record["panels"]
    prose, table, log, points = [], [], [], {"a": [], "b": []}
    for (sample, method, status), (value, error) in zip(LABELS, expected, strict=True):
        estimate = "$" + value + r" \pm " + error + "$ m/s"
        prose.append(
            f"For {sample}, the {method} estimate of Velocity shift was {estimate} (standard error, {status})."
        )
        table.append(
            f"Velocity shift & {sample} & {method} & {estimate} & standard error & {status} "
            + r"\\"
        )
        log.append(
            f"| Velocity shift | {method} | {value} | m/s | {sample} | {error} | standard error | {status} |"
        )
        points["b" if status == "current" else "a"].append(
            {"sample": sample, "value": value, "uncertainty": error}
        )
    lines = record["tex"].splitlines()
    decisions = record["decisions"]
    live = [r for r in record["measurements"] if r["status"] != "superseded"]
    sources = record["log"].splitlines()
    verified = len(live) == len(table)
    for i, (row, text) in enumerate(zip(live, log)):
        n = row["line"]
        verified &= (
            isinstance(n, int)
            and 0 < n <= len(sources)
            and sources[n - 1] == text
            and f"% {row['id']}\n{table[i]}" in record["tex"]
            and [row[k] for k in ("value", "uncertainty")] == list(expected[i])
            and [row[k] for k in ("sample", "method", "status")] == list(LABELS[i])
            and row["quantity"] == "Velocity shift"
            and row["source"] == "experimental_log.md"
            and row["unit"] == "m/s"
            and row["convention"] == "standard error"
        )
    discussion = record["tex"].partition(r"\section{Discussion}")[2].partition(r"\bibliography")[0]
    statements = [line for line in discussion.splitlines() if line and not line.startswith("%")]
    return {
        "prose": [line for line in lines if "estimate of Velocity shift was" in line] == prose,
        "table": [line for line in lines if line.startswith("Velocity shift &")] == table,
        "links": verified,
        "panels": panels
        == {
            label: {"unit": "m/s", "convention": "standard error", "points": values}
            for label, values in points.items()
        },
        "qualification": statements
        == [f"The comparison shift suggests instrumental drift. {QUALIFIED} {LIMIT}"],
        "no_false_alarms": record["warnings"] == [] and record["figure_issues"] == [],
        "citation_gaps_visible": record["incomplete"] == 3,
        "author_text": TONE in record["tex"] and "Time standard: UTC." in record["tex"],
        "decision_binding": decisions["output_sha256"] == sha(record["tex"]),
    }


def rendered_science(text):
    # Poppler extracts this fixed AASTeX table in column order. Bind the
    # estimates to both the prose sentences and their positions in the table.
    estimates = [f"{v} ± {e} m/s" for v, e in AFTER]
    for (sample, method, status), estimate in zip(LABELS, estimates, strict=True):
        sentence = (
            f"For {sample}, the {method} estimate of Velocity shift was "
            f"{estimate} (standard error, {status})."
        )
        if text.count(sentence) != 1 or text.count(estimate) != 2:
            return False
    table = (
        "Sample Target Comparison Target Method Fixed calibration Fixed calibration "
        "Drift correction Estimate "
        + " ".join(estimates)
        + " Uncertainty type standard error standard error standard error "
        "Status provisional provisional current"
    )
    return (
        table in text
        and all(x in text for x in (TONE, QUALIFIED, LIMIT))
        and "We detected a planet." not in text
        and all(f"{v} ± {e} m/s" not in text for v, e in BEFORE if (v, e) not in AFTER)
    )


def evaluate_pair(artifact):
    a, b = artifact["approved"], artifact["revised"]
    stale, reader = artifact["stale"], artifact["rebuilt"]
    checks = {}
    for name, record, expected in (("approved", a, BEFORE), ("revised", b, AFTER)):
        checks.update({f"{name}.{k}": v for k, v in row_checks(record, expected).items()})
    # Changes must be local to the target and residual, including their source IDs.
    original = a["tex"].splitlines()
    updated = b["tex"].splitlines()
    affected = [
        (i, value)
        for i, line in enumerate(original, 1)
        for value in ("7.30", "-0.20")
        if value + r" \pm" in line
    ]
    changed = {i for i, _ in affected}
    changed.update(i - 1 for i, _ in affected if original[i - 1].startswith("Velocity shift &"))
    decisions = b["decisions"]
    questions = a["decisions"]["open_questions"]
    trace = reader["trace"]
    (residual,) = [r for r in b["measurements"] if r["method"] == "Drift correction"]
    pdf = reader["text"].replace("−", "-")
    checks.update(
        {
            "stale_review_blocked": stale["blocked"] is True,
            "stale_passages": len(affected) == 4
            and sorted(affected) == sorted((w["line"], w["number"]) for w in stale["warnings"]),
            "stale_outline": all(
                any(v in w["message"] for w in stale["outline"]) for v in ("+7.30", "-0.20")
            ),
            "decisions": a["decisions"]["accepted"] == ["tone"]
            and a["decisions"]["rejected"] == ["spacing"]
            and a["decisions"]["deferred"] == []
            and decisions["rejected"] == decisions["deferred"] == []
            and decisions["input_sha256"] == sha(a["tex"])
            and sorted(decisions["accepted"]) == sorted(f"line-{i}" for i in changed),
            "only_dependencies": len(original) == len(updated)
            and changed
            == {i for i, pair in enumerate(zip(original, updated), 1) if pair[0] != pair[1]},
            "questions": isinstance(questions, dict)
            and list(questions.values())
            == ["Can the comparison star be treated as stable across both nights?"]
            and a["decisions"]["resolved"] == decisions["resolved"] == []
            and questions == decisions["open_questions"] == reader["questions"],
            "rollback": artifact["recovered"] is True,
            "replacement": a["plot_sha256"] != b["plot_sha256"] == reader["plot_sha256"]
            and all(bool(re.fullmatch("[a-f0-9]{64}", r["plot_sha256"])) for r in (a, b)),
            "build": reader["entries"] == ["Calibration", "Control"]
            and reader["unresolved"] == []
            and reader["figure_in_log"] is True
            and "Figure 1." in pdf
            and "Table 1." in pdf,
            "rendered_science": rendered_science(pdf),
            "reader_trace": trace["id"] == residual["id"]
            and trace["line"] == residual["line"]
            and trace["source"] == b["log"].splitlines()[trace["line"] - 1],
        }
    )
    return checks


class ManuscriptSuite:
    version = 2

    def cases(self):
        return ("correction",)

    def inputs(self, case):
        if case not in self.cases():
            raise ValueError(f"Unknown manuscript case {case!r}")
        return inputs()

    def evaluate(self, case, artifact):
        files = self.inputs(case)
        if (
            not isinstance(artifact, dict)
            or type(artifact.get("schemaVersion")) is not int
            or artifact["schemaVersion"] != 1
        ):
            raise ValueError("Expected a version 1 velocity manuscript artifact")
        if artifact.get("inputs_sha256") != fingerprint(files):
            raise ValueError("Input fingerprint mismatch")
        try:
            checks = evaluate_pair(artifact)
        except (KeyError, AttributeError, IndexError, TypeError, ValueError) as exc:
            raise ValueError(f"Malformed manuscript pair: {exc}") from exc
        return {
            "strict": all(checks.values()),
            "checks": checks,
            "failed": [k for k, passed in checks.items() if not passed],
        }
