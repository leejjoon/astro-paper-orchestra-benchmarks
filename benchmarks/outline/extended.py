"""Combine verified V3.1 extended suites offline, without pooling retries."""

import argparse
import os
from pathlib import Path
from urllib.parse import quote

from .cases import suite_trials
from .extended_score import LABELS, SHORT
from .protocol import ROOT, usd
from .report import load_results, require, summary, write_csv
from .view import OUTCOME, h, sec, table


def collect(folders, out):
    rows = []
    requests = {}
    runs = set()
    models = set()
    baseline = None
    for folder in folders:
        spec, batch = load_results(folder)
        require(spec.get("extended") and (folder / "report.html").is_file(), folder)
        if baseline is None:
            baseline = spec
        for key in ("backend", "worker", "inputs", "max_tokens"):
            require(spec[key] == baseline[key], key)
        names = set(spec["models"].values())
        require(models.isdisjoint(names), "duplicate models, keep rechecks separate")
        models.update(names)
        link = quote(os.path.relpath(folder / "report.html", out))
        for r in batch:
            require(r["run_id"] not in runs, "duplicate run ID")
            runs.add(r["run_id"])
            for stage in r["stages"]:
                key = (r["trial"], stage["callId"])
                require(requests.setdefault(key, stage["request"]) == stage["request"], key)
            rows.append(
                {
                    **r,
                    "provider": spec["provider"],
                    "link": f"{link}#{r['lane']}-{r['trial']}",
                    "http_status": r["stages"][-1].get("http_status"),
                    "misses": ", ".join(k for k, v in r.get("checks", {}).items() if not v),
                }
            )
    return rows


def cell(row):
    if row["published"]:
        label = row["misses"] or "Pass"
        style = "review" if row["misses"] else "pass"
    else:
        status = row["http_status"]
        label = (
            f"HTTP {status}"
            if status and status >= 400
            else (
                row.get("validation_rule")
                or row.get("failure")
                or OUTCOME.get(row["outcome"], row["outcome"])
            )
        )
        style = "failed"
    return f'<td><a class="chip {style}" href="{h(row["link"])}">{h(label)}</a></td>'


def build(folders, out):
    require(
        ROOT / "paper_output" in out.resolve().parents,
        "store reports under paper_output/",
    )
    rows = collect(folders, out)
    stats = sorted(summary(rows), key=lambda s: (-s["strict"], -s["published"], s["model"]))
    trials = suite_trials(True)
    matrix = []
    for s in stats:
        by = {r["trial"]: r for r in rows if r["model"] == s["model"]}
        first = by[trials[0]]
        s.update(provider=first["provider"], effort=first["effort"])
        pair = [by[t].get("checks", {}).get("metadata") for t in ("band", "timing")]
        s["metadata_pair"] = None if None in pair else all(pair)
        passes = s["strict"] if s["published"] else "—"
        cost = usd(sum(r.get("chargedNanos", 0) for r in by.values()))
        matrix.append(
            f"<tr><th>{h(s['model'])}<br><small>{h(s['provider'])}</small></th>"
            f"<td>{s['published']}</td><td>{passes}</td>"
            + "".join(cell(by[t]) for t in trials)
            + f"<td>{sec(s['median_provider_ms'])}</td><td>{cost}</td></tr>"
        )
    published = [r for r in rows if r["published"]]
    passed = sum(r["strict"] for r in published)
    checks = []
    for k, label in LABELS.items():
        n = sum(r["checks"][k] for r in published)
        checks.append(
            f"<tr><th>{h(k)}</th><td>{h(label)}</td><td>{n}</td><td>{len(published) - n}</td></tr>"
        )
    page = Path(__file__).with_name("header.html").read_text(encoding="utf-8")
    page += f"""<p class="kicker">Paper Orchestra · V3.1 · Extended astronomy cases</p>
    <h1>How well do the outlines use the observing record?</h1>
    <p class="lead">{len(stats)} models across {len(rows)} trials. The worker produced
    {len(published)} outlines and {passed} passed all {len(LABELS)} checks.</p>
    <p>Gateway charges {usd(sum(r.get("chargedNanos", 0) for r in rows))} ·
    Outstanding {usd(sum(r["reservedNanos"] for r in rows))}</p></header>
    <section><h2>Results by case</h2>
    <p>Select a cell for the full trial. Amber cells list missed checks. Red cells show
    where the run stopped. A dash in Pass means there was no outline to score.</p>"""
    page += table(
        ["Model", "Produced", "Pass", *(SHORT[t] for t in trials), "Seconds", "Charge"],
        matrix,
    )
    page += """<p class="meta">Seconds are median provider time across published outlines,
    including both calls. Charges include all attempts. Concurrency and reasoning settings
    vary by provider and model. Each case ran once per model.</p></section>
    <section><h2>What passed in the published outlines?</h2>"""
    page += table(["Check", "Expectation", "Pass", "Miss"], checks)
    both = sum(s["metadata_pair"] is True for s in stats)
    available = sum(s["metadata_pair"] is not None for s in stats)
    page += f"""<p>{both} of {available} models with both photometry outlines asked about the
    missing passband and the missing timestamp scale in the respective cases.</p>
    <p>All records are synthetic. The worker copies source text locally. Figures are filenames
    with captions. Search queries are proposals. Keyword checks can miss synonyms or accept
    vague questions. A pass can include open author questions and other worker warnings.</p>
    </section></main></body></html>"""
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, encoding="utf-8")
    write_csv(
        out / "models.csv",
        [k for k in stats[0] if k not in ("repeat_pair", "revision_pair")],
        stats,
    )
    write_csv(
        out / "trials.csv",
        [
            "provider",
            "model",
            "effort",
            "trial",
            "run_id",
            "published",
            "strict",
            "misses",
            "outcome",
            "http_status",
            "failure",
            "validation_rule",
            "durationMs",
            "chargedNanos",
            "reservedNanos",
            "link",
        ],
        rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    build(args.folders, args.out)
