"""Match completed benchmark suites by model, case and normalized gateway request."""

import argparse
import os
from pathlib import Path
from urllib.parse import quote

from .cases import TRIALS
from .protocol import BUDGETS, compatible
from .report import (
    load_controls,
    load_results,
    median_field,
    read,
    require,
    summary,
    write_csv,
)
from .view import SHORT, css, h, sec, table, verdict


def matched(folders):
    """Require identical requests except for run ID and output budget."""
    baseline = {}
    seen = set()
    previous = None
    suites = []
    for folder in folders:
        spec, rows = load_results(folder)
        controls = load_controls(folder, spec, rows)
        budget = spec["max_tokens"]
        require(budget in BUDGETS, folder)
        require(compatible(previous, spec) if previous else budget == BUDGETS[0], folder)
        calls = {(r["model"], r["trial"]): r for r in rows + controls}
        if not previous:
            baseline = {k: r["request"] for k, r in calls.items()}
        require(calls.keys() == baseline.keys(), folder)
        for key, row in calls.items():
            require(row["run_id"] not in seen, key)
            seen.add(row["run_id"])
            if previous:
                require(
                    row.get("baseline_request") == baseline[key]
                    and row.get("max_tokens") == budget,
                    key,
                )
        suites.append((budget, folder, calls))
        previous = spec
    return suites


def usage_comparison(suites, models):
    missing = {
        m
        for _, _, calls in suites
        for (m, trial), row in calls.items()
        if trial != "control" and row.get("outputTokens") is None
    }
    if missing == set(models):
        return ""
    body = []
    for budget, _, calls in suites:
        rows = [r for (m, t), r in calls.items() if m not in missing and t != "control"]
        larger = [r for r in rows if r["outputTokens"] > BUDGETS[0]]
        values = [
            len(rows),
            sum(r["published"] for r in rows),
            sum(r.get("science", False) for r in rows),
            sum(r.get("strict", False) for r in rows),
            f"{sum(r['outputTokens'] for r in rows):,}",
            sec(median_field(rows, "durationMs")),
            len(larger),
            sum(r.get("strict", False) for r in larger),
        ]
        body.append(
            f"<tr><th>{budget:,}</th>" + "".join(f"<td>{value}</td>" for value in values) + "</tr>"
        )
    coverage = (
        f"Models with missing usage at any budget are excluded here, including {h(', '.join(sorted(missing)))}."
        if missing
        else "All models reported usage on every outline attempt."
    )
    return (
        "<section><h2>What did the extra tokens buy?</h2>"
        f"<p>Matched results for {len(models) - len(missing)} models with complete outline usage. {coverage}</p>"
        + table(
            [
                "Budget",
                "Trials",
                "Published",
                "Evidence",
                "Passed",
                "Tokens used",
                "Median s",
                "Over 8,192",
                "Passed over 8,192",
            ],
            body,
        )
        + '<p class="meta">Evidence covers scientific checks and source links. Passed also requires the specified format. '
        "The last two columns count attempts that actually used more than 8,192 output tokens and how many of those passed.</p></section>"
    )


def compare(folders, out):
    suites = matched(folders)
    budgets = [f"{n:,}" for n, _, _ in suites]
    models = sorted({m for m, _ in suites[0][2]})
    all_rows = []
    totals = []
    models_summary = []
    case_cells = {key: [] for key in suites[0][2]}
    interrupted = set()
    current = {row["run_id"] for _, _, calls in suites for row in calls.values()}
    for budget, folder, calls in suites:
        link = quote(os.path.relpath(folder / "report.html", out))
        replaced = set()
        for path in (out / "interrupted" / folder.name).glob("m*/*/metrics.json"):
            original = read(path)
            key = (original["model"], original["trial"])
            require(
                original["outcome"] == "started"
                and key in calls
                and original["run_id"] not in current | interrupted
                and original["request"] == calls[key]["request"],
                path,
            )
            replaced.add(key)
            interrupted.add(original["run_id"])
        outlines = [r for r in calls.values() if r["trial"] != "control"]
        controls = {m: row for (m, t), row in calls.items() if t == "control"}
        stats = summary(outlines)
        passed = sum(s["strict"] for s in stats)
        timeouts = sum(s["timeouts"] for s in stats)
        clean = sum(s["strict_without_flags"] for s in stats)
        exact = f"{sum(c['exact'] for c in controls.values())}/{len(controls)}" if controls else "—"
        capped = sum(s["capped"] for s in stats)
        rejected = sum(s["rejected"] for s in stats)
        published = sum(s["published"] for s in stats)
        other = len(outlines) - published - capped - rejected - timeouts
        totals.append(
            f'<tr><th><a href="{link}">{budget:,}</a></th><td>{len(outlines)}</td>'
            f"<td>{capped}</td><td>{timeouts}</td><td>{rejected}</td><td>{other}</td>"
            f"<td>{published}</td><td>{passed}</td><td>{clean}</td>"
            f"<td>{sec(median_field(outlines, 'durationMs'))}</td><td>{exact}</td></tr>"
        )
        for s in stats:
            control = controls.get(s["model"], {})
            models_summary.append({"budget": budget, **s, "control_exact": control.get("exact")})
        for key, row in calls.items():
            if key[1] == "control":
                label = (
                    "Exact"
                    if row["exact"]
                    else (
                        "Mismatch"
                        if row.get("mismatches")
                        else row.get("failure") or row["outcome"]
                    )
                )
                color = "pass" if row["exact"] else "failed"
                target = link + "#control"
            else:
                label = verdict(row)
                color = css(row)
                target = link + "#" + row["lane"] + "-" + row["trial"]
            tokens = row.get("outputTokens")
            marker = "*" if key in replaced else ""
            cell = f'<td><a class="chip {color}" href="{target}">{h(label)}{marker}</a></td>'
            cell += f"<td>{tokens if tokens is not None else '—'}</td><td>{sec(row.get('durationMs'))}</td>"
            case_cells[key].append(cell)
            all_rows.append(
                {"budget": budget, "result": label, "replacement": key in replaced, **row}
            )
    header = Path(__file__).with_name("header.html").read_text(encoding="utf-8")
    parts = [
        header,
        '<p class="kicker">Paper Orchestra / Outline v2</p>',
        "<h1>Does a larger output budget help?</h1>",
        (
            f"<p>{len(models)} models · {len(TRIALS)} outline requests per model at each budget. "
            "The benchmark verified identical request content after excluding the run ID and normalizing the output limit.</p></header>"
        ),
        "<section><h2>Outcomes by output budget</h2>",
        table(
            [
                "Tokens",
                "Trials",
                "Capped",
                "Timeout",
                "Rejected",
                "Other",
                "Published",
                "Passed",
                "No flags",
                "Median s",
                "Control",
            ],
            totals,
        ),
        (
            '<p class="meta">Select a budget to open its report. Rejected counts worker validation failures. '
            "Passed counts published outlines meeting the evidence and format rubric. No flags also requires zero worker warnings and table citation flags. "
            "Median time covers all outline attempts. The extraction controls are scored separately.</p>"
        ),
        (
            "<p>Each case has one observation per budget, with one duplicate spectra request. "
            "The budgets ran in ascending order for each model. Sampling and server load can affect results. "
            "A pass still requires scientific review.</p></section>"
        ),
    ]
    parts.append(usage_comparison(suites, models))
    if interrupted:
        parts.append(
            f"<section><h2>Interrupted measurements</h2><p>* marks a fresh measurement after an interrupted test. "
            f"The comparison excludes {len(interrupted)} interrupted attempts with no recorded terminal outcome. "
            "Their original records are preserved in the interrupted directory.</p></section>"
        )
    for model in models:
        body = []
        for trial in (*TRIALS, "control"):
            if (model, trial) in case_cells:
                body.append(
                    '<tr><th scope="row">'
                    + SHORT.get(trial, "Control")
                    + "</th>"
                    + "".join(case_cells[model, trial])
                    + "</tr>"
                )
        parts.extend(
            [
                f"<section><h2>{h(model)}</h2>",
                table(["Case", *[field for n in budgets for field in (n, "Used", "Sec")]], body),
                (
                    '<p class="meta">Select a result to inspect its record. Used shows provider-reported output tokens. '
                    "A dash means usage was unavailable. Deadline and Idle identify timeouts. Structure and Link check identify worker rejections.</p></section>"
                ),
            ]
        )
    out.mkdir(exist_ok=True, parents=True)
    (out / "index.html").write_text("".join(parts) + "</main></body></html>", encoding="utf-8")
    write_csv(out / "models.csv", list(models_summary[0]), models_summary)
    write_csv(
        out / "trials.csv",
        [
            "model",
            "trial",
            "budget",
            "replacement",
            "result",
            "outcome",
            "failure",
            "durationMs",
            "firstAnswerMs",
            "inputTokens",
            "outputTokens",
            "published",
            "strict",
            "warning_count",
            "citation_flag_count",
            "exact",
            "claims_aligned",
            "links_known",
            "run_id",
            "request",
            "baseline_request",
        ],
        all_rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if len(args.folders) < 2:
        parser.error("Supply the 8,192-token baseline followed by at least one larger budget.")
    os.umask(0o077)
    compare(args.folders, args.out)
