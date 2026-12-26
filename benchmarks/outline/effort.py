"""Compare extraction and outline trials run at fixed cost settings and varying effort."""

import argparse
import os
from pathlib import Path

from .cases import TRIALS
from .protocol import BUDGETS, EFFORTS, admitted, effort_spec
from .report import (
    load_controls,
    load_results,
    median_field,
    require,
    summary,
    write_csv,
)
from .view import h, render, sec, table


def validate_effort(level, row, seen, requests, wire):
    """Compare the gateway call and the actual provider payload independently."""
    key = (row["model"], row["trial"])
    require(row["run_id"] not in seen, key)
    seen.add(row["run_id"])
    require(row["max_tokens"] == BUDGETS[0] and row["wire_effort"] == level, key)
    require(requests.setdefault(row["trial"], row["request"]) == row["request"], key)
    require(wire.setdefault(key, row["wire_request"]) == row["wire_request"], key)
    if "reasoning_tokens" in row:
        n = row["reasoning_tokens"]
        require(type(n) is int and 0 <= n <= BUDGETS[0], key)
        require(row["outputTokens"] is None or n <= row["outputTokens"], key)


def collect(root, outlines):
    levels = [level for level in EFFORTS if (root / level / "suite.json").exists()]
    require(levels and set(outlines) <= set(levels), root)
    reference = None
    seen, requests, wire = set(), {}, {}
    results = {}
    for level in levels:
        folder = root / level
        spec, rows = load_results(folder, partial=True)
        reference = reference or spec
        require(spec == effort_spec(reference, level) and spec["max_tokens"] == BUDGETS[0], folder)
        controls = load_controls(folder, spec, rows)
        require(len(controls) == len(spec["models"]), folder)
        expected = {
            (c["model"], t) for c in controls if level in outlines and admitted(c) for t in TRIALS
        }
        require({(r["model"], r["trial"]) for r in rows} == expected, folder)
        for r in rows + controls:
            validate_effort(level, r, seen, requests, wire)
        results[level] = spec, rows, controls
    return results


def reasoning(row):
    if "reasoning_tokens" in row:
        return f"{row['reasoning_tokens']:,}"
    if row["reasoning_seen"]:
        return "Observed"
    return "Unreported" if row.get("outputTokens") is not None else "—"


def control_result(row):
    status = row.get("http_status")
    if status and status != 200:
        return f"HTTP {status}"
    if row["outcome"] == "extracted":
        return "Exact" if row["exact"] else "Mismatch"
    return row.get("failure") or row["outcome"]


def counts(rows):
    passed = [r for r in rows if r.get("strict")]
    return {
        "attempts": len(rows),
        "published": sum(r["published"] for r in rows),
        "evidence": sum(r.get("science", False) for r in rows),
        "passed": len(passed),
        "unflagged": sum(not r["warnings"] and not r["citation_flags"] for r in passed),
        "capped": sum(r["state"] == "LENGTH" for r in rows),
        "rejected": sum(r["outcome"].endswith("_rejected") for r in rows),
        "reasoning_seen": sum(r["reasoning_seen"] for r in rows),
        "median_ms": median_field(rows, "durationMs"),
        "median_tokens": median_field(rows, "outputTokens"),
    }


def totals(results, matched=None):
    body = []
    for level, (_, rows, _) in results.items():
        if not rows:
            continue
        stats = counts([r for r in rows if matched is None or r["model"] in matched])
        cols = [
            stats[k]
            for k in (
                "attempts",
                "published",
                "evidence",
                "passed",
                "unflagged",
                "capped",
                "rejected",
                "reasoning_seen",
            )
        ]
        cols.extend([sec(stats["median_ms"]), stats["median_tokens"]])
        name = f'<a href="{level}/report.html">{level}</a>'
        body.append(f"<tr><th>{name}</th>" + "".join(f"<td>{h(c)}</td>" for c in cols) + "</tr>")
    return table(
        [
            "Effort",
            "Trials",
            "Published",
            "Evidence",
            "Passed",
            "No flags",
            "Capped",
            "Rejected",
            "Reasoning",
            "Sec",
            "Tokens",
        ],
        body,
    )


def token_share(rows):
    measured = [r for r in rows if "reasoning_tokens" in r and r["outputTokens"] is not None]
    total = sum(r["outputTokens"] for r in measured)
    reasoning_total = sum(r["reasoning_tokens"] for r in measured)
    return {
        "measured": len(measured),
        "measured_output": total if measured else None,
        "measured_reasoning": reasoning_total if measured else None,
        "reasoning_pct": round(100 * reasoning_total / total, 1) if total else None,
        "reasoning_seen": sum(r["reasoning_seen"] for r in rows),
    }


def write_report(root, outlines):
    results = collect(root, outlines)
    models = list(next(iter(results.values()))[0]["models"].values())
    matched = set(models)
    all_rows = []
    stats = []
    for level, (spec, rows, controls) in results.items():
        all_rows.extend(rows + controls)
        if rows:
            matched.intersection_update(r["model"] for r in rows)
            summary_rows = summary(rows)
            for s in summary_rows:
                share = token_share([r for r in rows if r["model"] == s["model"]])
                stats.append({"effort": level, **s, **share})
            (root / level / "report.html").write_text(
                render(spec, rows, summary_rows, controls), encoding="utf-8"
            )
    fields = [
        "model",
        "effort",
        "trial",
        "outcome",
        "failure",
        "http_status",
        "firstOutputMs",
        "firstAnswerMs",
        "durationMs",
        "inputTokens",
        "outputTokens",
        "reasoning_tokens",
        "reasoning_seen",
        "finishReason",
        "published",
        "science",
        "format",
        "strict",
        "warning_count",
        "citation_flag_count",
        "exact",
        "mismatches",
        "claims_aligned",
        "links_known",
        "run_id",
        "request",
        "wire_request",
        "utc",
    ]
    write_csv(root / "trials.csv", fields, all_rows)
    if stats:
        write_csv(root / "models.csv", list(stats[0]), stats)
    parts = [Path(__file__).with_name("header.html").read_text(encoding="utf-8")]
    add = parts.append
    add('<p class="kicker">Paper Orchestra / Outline v2 / 8,192 tokens</p>')
    add("<h1>How much output goes to reasoning?</h1>")
    add(
        f"<p>{len(models)} models · {len(results)} settings · {len(all_rows)} calls. Default omits the effort field. None sends the literal setting <code>none</code>. The comparison verified that other provider request fields matched for each model and task.</p></header>"
    )
    if stats:
        add("<section><h2>Outline quality by effort</h2>")
        add(totals(results))
        add(
            '<p class="meta">Select an effort for individual outlines. Published means a candidate was generated. Evidence checks measurements and source links. Passed also requires the template and research counts. No flags excludes passes with warnings or table citation flags. Reasoning counts streams with reasoning events. Seconds and output tokens are medians of available values.</p>'
        )
        if matched and len(matched) < len(models):
            add("<h2>Same models at every outline setting</h2>")
            add("<p>" + h(", ".join(sorted(matched))) + "</p>")
            add(totals(results, matched))
        add(
            "<p>Each admitted model ran seven cases and one repeat. A rejected or interrupted extraction request excluded that model and setting from the outline comparison. A wrong answer on a completed control still qualified. Each run is a single observation. Sampling and server load can change results.</p></section>"
        )
        add("<section><h2>Reasoning as a share of outline output</h2>")
        add(
            "<p>Each percentage divides reported reasoning tokens by total output tokens on the same requests. A dash means the provider did not supply the breakdown. Select a model below for its extraction results.</p>"
        )
        labels = [level for level in results if level in outlines]
        body = []
        for i, m in enumerate(models):
            cells = []
            for level in labels:
                s = next((s for s in stats if s["model"] == m and s["effort"] == level), None)
                if not s:
                    content = "Skipped"
                elif s["reasoning_pct"] is None:
                    content = f"— · {s['reasoning_seen']}/{s['attempts']} streams"
                else:
                    content = (
                        f"{s['reasoning_pct']:.1f}% · {s['measured']}/{s['attempts']} measured"
                    )
                cells.append(f"<td>{content}</td>")
            body.append(
                f'<tr><th scope="row"><a href="#model-{i}">{h(m)}</a></th>{"".join(cells)}</tr>'
            )
        add(table(["Model", *labels], body))
        add(
            '<p class="meta">Streams counts calls with a reasoning event. A stream can lack these events even when the provider performs internal reasoning.</p></section>'
        )
    add("<section><h2>Extraction accuracy</h2>")
    lookup = {
        (c["model"], level): c for level, (_, _, controls) in results.items() for c in controls
    }
    matrix = []
    for m in models:
        cells = []
        for level in results:
            row = lookup[m, level]
            color = (
                "pass" if row["exact"] else "review" if row["outcome"] == "extracted" else "failed"
            )
            cells.append(
                f'<td><a class="chip {color}" href="#model-{models.index(m)}">{h(control_result(row))}</a></td>'
            )
        matrix.append(f'<tr><th scope="row">{h(m)}</th>' + "".join(cells) + "</tr>")
    add(table(["Model", *results], matrix))
    add(
        "<p>One extraction per cell. Exact requires both measurements and their evidence IDs, sample size, unit and uncertainty status. Select a cell to inspect timing and token counts for that model.</p></section>"
    )
    for i, m in enumerate(models):
        add(
            f'<section id="model-{i}"><small>Extraction and outline measurements</small><h2>{h(m)}</h2>'
        )
        body = []
        for level, (_, rows, _) in results.items():
            row = lookup[m, level]
            subset = [r for r in rows if r["model"] == m]
            s = counts(subset)
            rate = f"{s['passed']}/{len(subset)}" if subset else "—"
            values = [
                control_result(row),
                sec(row["firstAnswerMs"]),
                sec(row["durationMs"]),
                row.get("outputTokens") or "—",
                reasoning(row),
                rate,
                sec(s["median_ms"]),
            ]
            body.append(
                f"<tr><th>{level}</th>" + "".join(f"<td>{h(v)}</td>" for v in values) + "</tr>"
            )
        add(
            table(
                [
                    "Effort",
                    "Control",
                    "First answer s",
                    "Control s",
                    "Output",
                    "Reasoning",
                    "Outlines passed",
                    "Outline median s",
                ],
                body,
            )
        )
        add(
            '<p class="meta">Reasoning is the provider-reported count within output tokens. Observed means the stream included reasoning without a reported count. Unreported means neither signal was available. Only an explicit zero confirms zero reported tokens.</p></section>'
        )
    add("</main></body></html>")
    (root / "index.html").write_text("".join(parts), encoding="utf-8")
    print(len(all_rows), "calls,", len(matched), "models in common across outline settings")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--outlines", choices=EFFORTS, nargs="+", default=[])
    args = parser.parse_args()
    os.umask(0o077)
    write_report(args.folder, args.outlines)
