"""Compare v3 and v3.1 on the same cases, backend, catalog and token limits."""

import argparse
import os
from collections import Counter
from pathlib import Path
from statistics import median

from .cases import TRIALS
from .protocol import NANOS, usd
from .report import load_results, require, write_csv
from .view import SHORT, h, table


def result(row):
    if row.get("strict"):
        return "Pass"
    if row["published"]:
        return ", ".join(k for k, ok in row["checks"].items() if not ok)
    return row.get("validation_rule") or row.get("failure") or row["outcome"]


def collect(baseline, candidate):
    before, old = load_results(baseline)
    after, new = load_results(candidate)
    require(before.get("staged") and "staged_version" not in before, baseline)
    require(after == {**before, "worker": after["worker"], "staged_version": "3.1"}, candidate)
    require({r["run_id"] for r in old}.isdisjoint(r["run_id"] for r in new), "reused runs")
    for a, b in zip(old, new, strict=True):
        require((a["model"], a["trial"]) == (b["model"], b["trial"]), "unmatched trials")
        require(a["request"] != b["request"], "unchanged body prompt")
        if a["calls"] == b["calls"] == 2:
            require(
                a["stages"][1]["request"] != b["stages"][1]["request"], "unchanged research prompt"
            )
        yield before["provider"], a, b


def compare(pairs, out):
    out.mkdir(parents=True, exist_ok=True)
    trials = []
    seen = set()
    for baseline, candidate in pairs:
        for provider, a, b in collect(baseline, candidate):
            row = {
                "provider": provider,
                "model": a["model"],
                "trial": a["trial"],
                "effort": a["effort"],
            }
            for version, folder, r in (("v3", baseline, a), ("v31", candidate, b)):
                require(r["run_id"] not in seen, "duplicate run")
                seen.add(r["run_id"])
                row.update(
                    {
                        version + "_run_id": r["run_id"],
                        version + "_report": os.path.relpath(folder / "report.html", out)
                        + "#"
                        + r["lane"]
                        + "-"
                        + r["trial"],
                        version + "_result": result(r),
                        version + "_field": r.get("validation_field", ""),
                        version + "_published": r["published"],
                        version + "_pass": bool(r.get("strict")),
                        version + "_review": " | ".join(
                            f["reason"] for f in r.get("review_leads", [])
                        ),
                        version + "_ms": r["run_ms"],
                        version + "_nanos": r.get("chargedNanos", 0),
                        version + "_reserved": r["reservedNanos"],
                    }
                )
            row["repairs"] = " | ".join(b.get("question_repairs", []))
            trials.append(row)
    require(
        len({(r["provider"], r["model"], r["trial"]) for r in trials}) == len(trials),
        "duplicate model",
    )
    write_csv(out / "trials.csv", list(trials[0]), trials)
    totals, matrix, stats = [], [], []
    for provider, model in sorted({(r["provider"], r["model"]) for r in trials}):
        runs = [r for r in trials if (r["provider"], r["model"]) == (provider, model)]
        line = {"provider": provider, "model": model}
        for v in ("v3", "v31"):
            line[v + "_published"] = sum(r[v + "_published"] for r in runs)
            line[v + "_pass"] = sum(r[v + "_pass"] for r in runs)
            line[v + "_median_s"] = round(median(r[v + "_ms"] for r in runs) / 1000, 2)
            line[v + "_charged_usd"] = sum(r[v + "_nanos"] for r in runs) / NANOS
            line[v + "_reserved_usd"] = sum(r[v + "_reserved"] for r in runs) / NANOS
            line[v + "_passes_with_leads"] = sum(
                bool(r[v + "_review"]) and r[v + "_pass"] for r in runs
            )
        line["gains"] = sum(not r["v3_pass"] and r["v31_pass"] for r in runs)
        line["losses"] = sum(r["v3_pass"] and not r["v31_pass"] for r in runs)
        line["outlines_repaired"] = sum(bool(r["repairs"]) for r in runs)
        totals.append(line)
        columns = (
            "v3_pass",
            "v31_pass",
            "gains",
            "losses",
            "outlines_repaired",
            "v31_passes_with_leads",
            "v31_median_s",
            "v31_charged_usd",
        )
        stats.append(
            f'<tr><th scope="row">{h(model)}</th>'
            + "".join(f"<td>{line[k]}</td>" for k in columns)
            + "</tr>"
        )
        for version, label in (("v3", "3"), ("v31", "3.1")):
            cells = []
            for r in runs:
                status = r[version + "_result"]
                style = (
                    "pass"
                    if r[version + "_pass"]
                    else "review"
                    if r[version + "_published"]
                    else "failed"
                )
                if status == "Pass" and version == "v31" and r["repairs"]:
                    status += " *"
                cells.append(
                    f'<td><a class="chip {style}" href="{h(r[version + "_report"])}" title="{h(r[version + "_field"])}">{h(status)}</a></td>'
                )
            matrix.append(
                f'<tr><th scope="row">{h(model)} · {label}</th>' + "".join(cells) + "</tr>"
            )
    write_csv(out / "models.csv", list(totals[0]), totals)
    page = Path(__file__).with_name("header.html").read_text()
    page += '<p class="kicker">Paper Orchestra · Staged outlines</p><h1>V3 and V3.1 compared</h1>'
    page += f'<p>{len(totals)} models · {len(trials)} matched attempts per revision · {len(TRIALS)} synthetic trials per model</p><div class="metrics">'
    for key, label in (
        ("v3_pass", "V3 passes"),
        ("v31_pass", "V3.1 passes"),
        ("gains", "New passes"),
        ("losses", "Lost passes"),
    ):
        page += f"<div><strong>{sum(r[key] for r in totals)}</strong><small>{label}</small></div>"
    page += "</div></header><section><h2>Results by model</h2>"
    page += table(
        ["Model", "V3", "V3.1", "Gains", "Losses", "Repaired", "Review", "Median s", "USD"], stats
    )
    page += "<p>Scores include all attempts. Repaired counts published V3.1 outlines with punctuation edits. Review counts V3.1 passes with scientific review prompts. Median time includes failures. Costs cover all trials for the model on V3.1.</p>"
    page += f'<p>V3.1 gateway charges total {usd(sum(r["v31_nanos"] for r in trials))}, with {usd(sum(r["v31_reserved"] for r in trials))} still reserved. <a href="models.csv">Model totals</a> · <a href="trials.csv">Trial details</a></p></section>'
    page += "<section><h2>Paired cases</h2><p>Select a result for evidence and diagnostics. An asterisk marks a pass with repaired punctuation. Amber indicates an outline that missed checks. Pink indicates no published outline.</p>"
    page += table(
        ["Model · Version", *[SHORT[t] if t != "untrusted" else "Untrusted" for t in TRIALS]],
        matrix,
    )
    page += "<p>Each worker ran seven distinct synthetic inputs plus one repeat. Both use the same rubric and the same per-call limit of 4,096 tokens. Prompts and the research schema changed. Sampling and service load can affect differences. The benchmark does not establish scientific correctness.</p></section>"
    page += "<section><h2>Why no outline was published</h2>"
    reasons = [
        Counter(r[v + "_result"] for r in trials if not r[v + "_published"]) for v in ("v3", "v31")
    ]
    page += table(
        ["First recorded failure", "V3", "V3.1"],
        [
            f"<tr><th>{h(k)}</th><td>{reasons[0][k]}</td><td>{reasons[1][k]}</td></tr>"
            for k in sorted(set().union(*reasons))
        ],
    )
    (out / "index.html").write_text(page + "</section></main></body></html>", encoding="utf-8")
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pair",
        action="append",
        nargs=2,
        type=Path,
        required=True,
        metavar=("BASELINE", "CANDIDATE"),
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    compare(args.pair, args.out)
