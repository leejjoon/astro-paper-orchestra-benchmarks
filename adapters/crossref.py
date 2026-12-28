"""Collect a public Crossref pilot explicitly, or replay a saved snapshot offline."""

import argparse
import copy
import hashlib
import html
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from benchmarks.__main__ import fingerprint
from benchmarks.literature import cases as c
from benchmarks.literature.suite import TARGETS, doi

from .literature import revision, run_case

DIRECT = (c.DRIFT, c.ACTIVITY)
REFORMULATED = (
    "spectrograph HARPS wavelength calibration instrumental drift radial velocity systematic errors",
    "modeling stellar activity induced radial velocity variations photometry active regions",
)
STRATEGIES = ("direct", "reformulated", "hybrid")
ROOT = "https://api.crossref.org/works"
FILTER = "until-pub-date:2023-12-31,type:journal-article"


def references(work):
    return [r["DOI"] for r in work.get("reference", []) if r.get("DOI")][:10]


def collect(raw):
    """Write through each completed response. Never overwrite an earlier experiment."""
    raw.mkdir(mode=0o700, parents=True, exist_ok=False)

    def fetch(name, url):
        start = time.monotonic()
        with urllib.request.urlopen(url, timeout=45) as response:
            page = json.load(response)["message"]
        record = {"url": url, "message": page, "elapsed": round(time.monotonic() - start, 3)}
        (raw / name).write_text(json.dumps(record))
        time.sleep(1)
        return page

    seeds = []
    for prefix, pair in [("crossref", DIRECT), ("guided", REFORMULATED)]:
        for i, query in enumerate(pair):
            params = {"query.bibliographic": query, "rows": 10, "filter": FILTER}
            page = fetch(f"{prefix}{i}.json", ROOT + "?" + urllib.parse.urlencode(params))
            if pair == DIRECT:
                seeds.append(page["items"][0])
    for ref in dict.fromkeys(ref for seed in seeds for ref in references(seed)):
        name = hashlib.sha256(ref.encode()).hexdigest() + ".json"
        fetch(name, ROOT + "/" + urllib.parse.quote(ref, safe="/"))


def normalize(row):
    def plain(text):
        return " ".join(html.unescape(re.sub("<[^>]*>", " ", text)).split())

    date = row["published"]["date-parts"][0]
    return {
        "doi": row["DOI"].lower(),
        "title": plain(" ".join(row["title"] + row.get("subtitle", []))),
        "year": date[0],
        "publicationDate": "-".join(f"{v:02d}" for v in date),
        "authors": [
            {"name": author["family"]} for author in row.get("author", []) if author.get("family")
        ],
        "abstract": plain(row.get("abstract", "")),
    }


def prepare(raw, strategy):
    queries = {}
    follow = {}
    elapsed = {}
    for prefix, pair in [("crossref", DIRECT), ("guided", REFORMULATED)]:
        if strategy != "hybrid" and (strategy == "direct") != (prefix == "crossref"):
            continue
        for i, query in enumerate(pair):
            page = json.loads((raw / f"{prefix}{i}.json").read_text())
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(page["url"]).query)
            if params.get("query.bibliographic") != [query] or params.get("filter") != [FILTER]:
                raise ValueError("Unexpected search settings")
            works = page["message"]["items"]
            if len(works) != 10:
                raise ValueError("Incomplete top ten")
            elapsed[query] = page["elapsed"]
            queries[query] = [normalize(row) for row in works]
            if strategy == "hybrid" and prefix == "crossref":
                key = "doi:" + works[0]["DOI"].lower()
                follow[key] = []
                for ref in references(works[0]):
                    file = raw / (hashlib.sha256(ref.encode()).hexdigest() + ".json")
                    entry = json.loads(file.read_text())
                    record = normalize(entry["message"])
                    if record["doi"] != ref.lower():
                        raise ValueError("Incorrect reference identity")
                    elapsed[record["doi"]] = entry["elapsed"]
                    follow[key].append(record)
    return search_inputs(queries, follow), elapsed


def search_inputs(queries, follow):
    """Use only public metadata, with no seeded author papers or fixture policies."""
    files = c.inputs("assisted")
    outline = copy.deepcopy(c.OUTLINE)
    plan = outline["intro_related_work_plan"]
    plan["introduction_strategy"]["search_directions"] = list(queries)[::2]
    plan["related_work_strategy"]["subsections"][0]["limitation_search_queries"] = list(queries)[
        1::2
    ]
    return {
        "idea.md": files["idea.md"],
        "experimental_log.md": files["experimental_log.md"],
        "scenario.json": c.encode(
            {
                "mode": "automatic",
                "cutoff": c.CUTOFF,
                "queries": [],
                "follow": [k[4:] for k in follow],
            }
        ),
        "outline.json": c.encode(outline),
        "catalog.json": c.encode({"search": queries, "citation": follow}),
    }


def summarize(files, candidate):
    pages = json.loads(files["catalog.json"])
    papers = candidate["reading_list"]["papers"]
    requests = candidate["reading_list"]["requests"]
    if any(request["status"] not in ("ok", "ambiguous") for request in requests):
        raise ValueError("Replay has an incomplete search")
    retrieved = {
        row["doi"] for pageset in pages.values() for page in pageset.values() for row in page
    }
    ambiguous = {doi(p) for r in requests for p in r.get("candidates", [])}
    recorded = {doi(p) for p in papers.values()}
    if recorded | ambiguous != retrieved or len(papers) != len(recorded):
        raise ValueError("Catalog identities changed during replay")
    approved = {doi(p) for p in papers.values() if p["eligible"]}
    if approved != {row["doi"] for row in candidate["bibliography"]}:
        raise ValueError("Bibliography differs from selection")
    targets = set.union(*TARGETS.values())
    return {
        "unique": len(retrieved),
        "recorded": len(recorded),
        "selected": len(approved),
        "unresolved": sorted(ambiguous - recorded),
        "pending": sum(p["policy"] == "pending_review" for p in papers.values()),
        "retrieved_targets": sorted(targets & retrieved),
        "selected_targets": sorted(targets & approved),
        "no_abstract": sorted(targets & {doi(p) for p in papers.values() if not p.get("abstract")}),
        "issues": candidate["reading_list"]["problems"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument(
        "--collect", action="store_true", help="Contact Crossref for fresh public records"
    )
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    if args.collect:
        collect(args.raw)
    manifest = {
        "benchmark": revision(Path(__file__).resolve().parents[1]),
        "application": revision(args.app),
        "model_calls": 0,
        "trials": {},
    }
    for strategy in STRATEGIES:
        files, elapsed = prepare(args.raw, strategy)
        candidate = run_case(args.app.resolve(), out / strategy, files)
        trial = summarize(files, candidate)
        trial.update(
            inputs_sha256=fingerprint(files),
            catalog_requests=len(elapsed),
            catalog_seconds=round(sum(elapsed.values()), 3),
        )
        manifest["trials"][strategy] = trial
        (out / "report.json").write_text(c.encode(manifest))
        print(strategy, trial)


if __name__ == "__main__":
    main()
