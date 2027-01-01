"""Compare ADS and Semantic Scholar with the application's actual catalog and selection code."""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from benchmarks.__main__ import fingerprint
from benchmarks.literature import cases as c
from benchmarks.literature.suite import TARGETS

from .crossref import DIRECT, REFORMULATED, prepare, search_inputs
from .literature import revision, run_case

PAIRS = {"direct": DIRECT, "rewritten": REFORMULATED}
QUERIES = DIRECT + REFORMULATED
DOIS = sorted(set.union(*TARGETS.values()))
SOURCES = ("ads", "s2")
ENDPOINTS = {
    "ads": "https://api.adsabs.harvard.edu/v1/search/query",
    "s2": "https://api.semanticscholar.org/graph/v1/paper/",
}


class Transport:
    """Restrict authenticated requests to one origin. Keep only timing and status."""

    def __init__(self, source):
        self.source = source
        self.status = None
        self.retry = 0

    def get(self, url, **kwargs):
        import requests

        root = ENDPOINTS[self.source]
        if not (url == root if self.source == "ads" else url.startswith(root)):
            raise ValueError("Unexpected provider endpoint")
        kwargs["allow_redirects"] = False
        response = requests.get(url, **kwargs)
        self.status = response.status_code
        wait = response.headers.get("Retry-After", "")
        self.retry = int(wait) if wait.isdecimal() else 0
        if 300 <= self.status < 400:
            raise ValueError("Unexpected redirect")
        return response


def collect(app, folder, source, resume_from=None):
    """Collect one provider in a fresh process. Use only fixed public queries and DOIs."""
    sys.path.insert(0, str(app))
    from utils import scholar_utils as scholar

    if not (scholar.ADS_API_TOKEN if source == "ads" else scholar.S2_API_KEY):
        raise ValueError("Missing selected catalog credential")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    batch = {
        "source": source,
        "application": revision(app),
        "started": datetime.now(timezone.utc).isoformat(),
        "requests": [],
    }
    jobs = [("search", q) for q in QUERIES] + [("identifier", "doi:" + d) for d in DOIS]
    previous = {}
    if resume_from:
        saved = json.loads((resume_from / source / "snapshot.json").read_text())
        if saved["source"] != source or saved["application"] != batch["application"]:
            raise ValueError("Different source or app revision")
        previous = {(r["kind"], r["query"]): r for r in saved["requests"]}
        batch["resumed"] = batch["started"]
        batch["started"] = saved["started"]
    for kind, query in jobs:
        entry = previous.get((kind, query), {"kind": kind, "query": query, "attempts": []})
        batch["requests"].append(entry)
        if "rows" in entry:
            (folder / "snapshot.json").write_text(c.encode(batch))
            continue
        for attempt in range(2):
            http = Transport(source)
            start = time.monotonic()
            observation = {}
            with (
                patch.object(scholar, "LIT_SEARCH_BACKEND", source),
                patch.object(scholar, "requests", http),
            ):
                try:
                    rows, more = scholar.catalog_records(kind, query, limit=10)
                    entry.update(rows=rows, more=more)
                except Exception as exc:
                    # Raw exception strings, HTTP objects and headers never enter the snapshot.
                    observation["error"] = type(exc).__name__
            observation.update(status=http.status, seconds=round(time.monotonic() - start, 3))
            entry["attempts"].append(observation)
            (folder / "snapshot.json").write_text(c.encode(batch))
            print(
                source,
                kind,
                len(batch["requests"]),
                observation,
                "rows",
                len(entry.get("rows", [])),
                flush=True,
            )
            if "rows" in entry:
                break
            if http.status in (401, 403) or http.retry > 60:
                return 1
            if attempt or http.status not in (429, 500, 502, 503, 504, None):
                break
            time.sleep(max(20, http.retry))
        if "rows" not in entry and http.status == 429:
            return 1
        time.sleep(7 if source == "s2" else 0.4)
    return int(any("rows" not in r for r in batch["requests"]))


def row_doi(row):
    return (row.get("doi") or (row.get("externalIds") or {}).get("DOI") or "").casefold()


def index(batch):
    pages, lookups = {}, {}
    for request in batch["requests"]:
        if "rows" not in request:
            continue
        query, rows = request["query"], request["rows"]
        if request["kind"] == "search":
            if query not in QUERIES or len(rows) > 10 or query in pages:
                raise ValueError("Unexpected search page")
            pages[query] = rows
        elif request["kind"] == "identifier":
            ref = query.removeprefix("doi:")
            if len(rows) != 1 or row_doi(rows[0]) != ref:
                lookups[ref] = "unresolved"
            else:
                lookups[ref] = "abstract" if (rows[0].get("abstract") or "").strip() else "metadata"
    return pages, lookups


def select_pages(pages, sources, queries):
    # Preserve every hit in provider order. The application's identity rules do the merging.
    if any(q not in pages[s] for q in queries for s in sources):
        return None
    return {q: [row for s in sources for row in pages[s][q]] for q in queries}


def metrics(pages, result):
    listing = result["reading_list"]
    papers = listing["papers"]
    selected = {key for key, p in papers.items() if p["eligible"]}
    exports = {row["key"]: row["doi"].lower() for row in result["bibliography"]}
    if (
        set(exports) != selected
        or len(exports) != len(result["bibliography"])
        or set(result["citation_map"]) != selected
    ):
        raise ValueError("Selection and exports differ")
    for key, ref in exports.items():
        if ref and "doi:" + ref not in papers[key]["ids"]:
            raise ValueError("Exported DOI changed")
    if any(
        r["status"] not in ("ok", "ambiguous", "no_matches", "no_abstract")
        for r in listing["requests"]
    ):
        raise ValueError("Incomplete catalog replay")
    raw = [row for page in pages.values() for row in page]
    found = set(DOIS) & {row_doi(row) for row in raw}
    allowed = set(DOIS) & set(exports.values())
    if allowed - found:
        raise ValueError("Selected targets absent from search")
    return {
        "hits": len(raw),
        "recorded": len(papers),
        "ambiguous": sum(len(r.get("candidates", [])) for r in listing["requests"]),
        "abstracts": sum(bool((p["abstract"] or "").strip()) for p in papers.values()),
        "selected": len(selected),
        "pending": sum(p["policy"] == "pending_review" for p in papers.values()),
        "blocked": sum(p["policy"] == "may_cite" and not p["eligible"] for p in papers.values()),
        "found_targets": sorted(found),
        "selected_targets": sorted(allowed),
    }


def enrich(pages, search_hits):
    """Fill blank abstracts from topical search results alone. Ignore conflicting versions."""
    by_doi = {}
    for rows in search_hits.values():
        for row in rows:
            ref = row_doi(row)
            abstract = (row.get("abstract") or "").strip()
            if ref and abstract:
                by_doi.setdefault(ref, set()).add(abstract)
    abstracts = {ref: next(iter(values)) for ref, values in by_doi.items() if len(values) == 1}
    return {
        q: [
            dict(row, abstract=abstracts[row_doi(row)])
            if not (row.get("abstract") or "").strip() and abstracts.get(row_doi(row))
            else row
            for row in page
        ]
        for q, page in pages.items()
    }


def enrichment_inputs(original, pages, strategy):
    """Expose the same search hits as frozen DOI lookups without prefilling the input."""
    files = search_inputs(original, {})
    catalog = json.loads(files["catalog.json"])
    settings = json.loads(files["scenario.json"])
    settings["enrich_abstracts"] = strategy
    catalog["enrichment"] = {}
    for source in SOURCES if strategy == "ads-first" else (strategy,):
        by_doi = {
            "doi:" + row_doi(row): [] for rows in original.values() for row in rows if row_doi(row)
        }
        for rows in pages[source].values():
            for row in rows:
                key = "doi:" + row_doi(row)
                if key in by_doi and row not in by_doi[key]:
                    by_doi[key].append(row)
        catalog["enrichment"][source] = by_doi
    files["catalog.json"] = c.encode(catalog)
    files["scenario.json"] = c.encode(settings)
    return files


def replay(app, raw, out, crossref=None, app_enrichment=False):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {
        "application": revision(app),
        "benchmark": revision(Path(__file__).resolve().parents[1]),
        "model_calls": 0,
        "sources": {},
        "trials": {},
    }
    pages = {}
    for source in SOURCES:
        path = raw / source / "snapshot.json"
        text = path.read_text()
        batch = json.loads(text)
        if batch["source"] != source:
            raise ValueError("Incorrect catalog")
        pages[source], lookups = index(batch)
        attempts = [a for r in batch["requests"] for a in r["attempts"]]
        report["sources"][source] = {
            "snapshot_sha256": fingerprint({"snapshot.json": text}),
            "started": batch["started"],
            "resumed": batch.get("resumed"),
            "application": batch["application"],
            "searches": len(pages[source]),
            "lookup_results": lookups,
            "missing_lookups": sorted(set(DOIS) - set(lookups)),
            "attempts": len(attempts),
            "rate_limits": sum(a["status"] == 429 for a in attempts),
            "http_seconds": round(sum(a["seconds"] for a in attempts), 3),
        }
    trials = {}
    for label, queries in {**PAIRS, "both": QUERIES}.items():
        for sources in (("ads",), ("s2",), SOURCES):
            name = label + "-" + "-".join(sources)
            trials[name] = select_pages(pages, sources, queries)
    strategies = {}
    if crossref:
        files, _ = prepare(crossref, "reformulated")
        original = json.loads(files["catalog.json"])["search"]
        trials["crossref"] = original
        for source in (*SOURCES, "ads-first") if app_enrichment else SOURCES:
            required = SOURCES if source == "ads-first" else (source,)
            name = "crossref-" + source
            if any(set(pages[s]) != set(QUERIES) for s in required):
                trials[name] = None
            elif app_enrichment:
                strategies[name] = source
                trials[name] = original
            else:
                trials[name] = enrich(original, pages[source])
    for name, hits in trials.items():
        if hits is None:
            trial = {"status": "incomplete"}
        else:
            files = (
                enrichment_inputs(hits, pages, strategies[name])
                if name in strategies
                else search_inputs(hits, {})
            )
            candidate = run_case(app, out / name, files)
            trial = {
                "status": "ok",
                "inputs_sha256": fingerprint(files),
                **metrics(hits, candidate),
            }
            if name in strategies:
                papers = candidate["reading_list"]["papers"].values()
                trial["abstract_sources"] = {
                    source: sum(
                        p.get("abstract_source", {}).get("backend") == source for p in papers
                    )
                    for source in SOURCES
                }
                if trial["abstracts"] != report["trials"]["crossref"]["abstracts"] + sum(
                    trial["abstract_sources"].values()
                ):
                    raise ValueError("Missing attribution for new abstracts")
        report["trials"][name] = trial
        (out / "report.json").write_text(c.encode(report))
        if hits is None:
            print(name, "incomplete")
        else:
            print(name, len(trial["found_targets"]), len(trial["selected_targets"]))
    return 1 if any(t["status"] != "ok" for t in report["trials"].values()) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--crossref-raw", type=Path)
    parser.add_argument("--app-enrichment", action="store_true")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--collect", choices=SOURCES)
    action.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.app_enrichment and not args.crossref_raw:
        parser.error("--app-enrichment requires --crossref-raw")
    if args.collect:
        if args.crossref_raw:
            parser.error("--crossref-raw is only for offline replay")
        return collect(args.app.resolve(), args.raw / args.collect, args.collect, args.resume_from)
    else:
        if args.resume_from:
            parser.error("--resume-from requires --collect")
        return replay(
            args.app.resolve(), args.raw, args.out.resolve(), args.crossref_raw, args.app_enrichment
        )


if __name__ == "__main__":
    raise SystemExit(main())
