"""Grade discovery and writer eligibility separately on a closed, fully judged pool."""

from collections import Counter

from . import cases as c

TARGETS = {
    "instrument": {c.TRIFONOV, c.COFFINET},
    "activity": {c.DUMUSQUE, c.BOISSE},
}


def ratio(n, d):
    return n / d if d else None


def retrieval(found, relevant):
    hits = found & relevant
    return {
        "candidates": len(found),
        "hits": len(hits),
        "precision": ratio(len(hits), len(found)),
        "recall": ratio(len(hits), len(relevant)),
        "missing": sorted(relevant - found),
        "extra": sorted(found - relevant),
        "coverage": {topic: sorted(found & papers) for topic, papers in TARGETS.items()},
    }


def doi(paper):
    values = [i[4:].lower() for i in paper["ids"] if i.startswith("doi:")]
    if len(values) != 1:
        raise ValueError("Each candidate needs one DOI")
    return values[0]


def grade(case, artifact):
    report = artifact["reading_list"]
    papers = report["papers"]
    requests = report["requests"]
    citation_map = artifact["citation_map"]
    bibliography = artifact["bibliography"]
    if not isinstance(papers, dict) or not isinstance(citation_map, dict):
        raise ValueError("Expected papers and citation_map objects")
    if not isinstance(requests, list) or not isinstance(bibliography, list):
        raise ValueError("Expected requests and bibliography arrays")
    ids = {k: doi(p) for k, p in papers.items()}
    keys = {v: k for k, v in ids.items()}
    if any(
        type(p["eligible"]) is not bool or not isinstance(p["sources"], list)
        for p in papers.values()
    ):
        raise ValueError("Expected boolean eligibility and a source list")
    reviewed = case == "reviewed"
    automatic = case == "automatic"
    mode = "automatic" if automatic else "assisted"
    topics = {
        c.DRIFT: {c.TRIFONOV, c.COFFINET, c.DISTRACTOR},
        c.ACTIVITY: {c.DUMUSQUE, c.TRIFONOV, c.EXCLUDED, c.FUTURE},
    }
    if reviewed:
        topics["doi:" + c.DUMUSQUE] = {c.BOISSE, c.EXCLUDED}
    expected = {c.CERSULLO} | set.union(*topics.values())
    allowed = {c.CERSULLO}
    if reviewed or automatic:
        allowed |= {c.TRIFONOV, c.DUMUSQUE}
    if automatic:
        allowed.add(c.COFFINET)
    desired = {k: "pending_review" for k in expected}
    desired.update({k: "may_cite" for k in allowed})
    desired.update({c.CERSULLO: "must_cite", c.EXCLUDED: "excluded"})
    statuses = {
        "doi:" + c.AMBIGUOUS: "ambiguous",
        "doi:" + c.MISSING: "no_matches",
        c.EMPTY: "no_matches",
        **dict.fromkeys(topics, "ok"),
    }
    if case == "outage":
        statuses[c.FAILED] = "failed"
    by_query = {r["query"]: r for r in requests}
    actual = {ids[k] for k, p in papers.items() if p["eligible"]}
    exported = {k for k, p in papers.items() if p["eligible"]}
    cited = Counter((row["key"], row["doi"].lower()) for row in bibliography)
    sections = {c.DRIFT: "Introduction", c.ACTIVITY: "Related Work: Intrinsic variability"}
    provenance = True
    for query, expected_ids in topics.items():
        record = by_query.get(query, {})
        origin = "citation" if query.startswith("doi:") else "search"
        provenance &= (
            record.get("origin") == origin
            and record.get("cutoff") == c.CUTOFF
            and Counter(ids.get(k) for k in record.get("keys", [])) == Counter(expected_ids)
        )
        for paper_id in expected_ids:
            sources = papers.get(keys.get(paper_id), {}).get("sources", [])
            provenance &= any(
                s.get("origin") == origin
                and s.get("query") == query
                and s.get("cutoff") == c.CUTOFF
                and s.get("reason", "").strip()
                and "doi:" + paper_id in s.get("identifiers", [])
                and (
                    s.get("referrer") == keys.get(c.DUMUSQUE)
                    if origin == "citation"
                    else s.get("section") == sections[query] and s.get("question")
                )
                for s in sources
            )
    discovered = {
        ids[k]
        for k, p in papers.items()
        if any(s["origin"] in ("search", "citation") for s in p["sources"])
    }
    relevant = {c.TRIFONOV, c.COFFINET, c.DUMUSQUE}
    if reviewed:
        relevant.add(c.BOISSE)
    late = papers.get(keys.get(c.FUTURE), {})
    rows = c.catalog()["search"]
    titles = {row["doi"]: row["title"] for page in rows.values() for row in page}
    titles[c.BOISSE] = "SOAP"
    titles[c.CERSULLO] = (
        "New wavelength calibration for echelle spectrographs using Fabry-Pérot etalons"
    )
    checks = {
        "identities": all(titles.get(ids[k]) == p["title"] for k, p in papers.items()),
        "settings": report["mode"] == mode and report["cutoff"] == c.CUTOFF,
        "search_outcomes": len(requests) == len(statuses)
        and {q: r["status"] for q, r in by_query.items()} == statuses,
        "unique_records": Counter(ids.values()) == Counter(expected)
        and all(k == p["key"] for k, p in papers.items()),
        "both_explanations": all(discovered & topic for topic in TARGETS.values()),
        "provenance": provenance,
        "required": keys.get(c.CERSULLO) == "Etalon"
        and "Calibration method only." in papers["Etalon"]["notes"]
        and any(s["origin"] == "author" for s in papers["Etalon"]["sources"]),
        "cutoff": not late.get("eligible", True) and any("cutoff" in i for i in late["issues"]),
        "decisions": {ids[k]: p["policy"] for k, p in papers.items()} == desired
        and all(p["decision_reason"].strip() for p in papers.values()),
        "selection": actual == allowed,
        "exports": cited == Counter((k, ids[k]) for k in exported)
        and set(citation_map) == exported
        and all(
            row["citation_key"] == k
            and row["title"] == papers[k]["title"]
            and row["policy"] == papers[k]["policy"]
            for k, row in citation_map.items()
        ),
    }
    if reviewed:
        initial = artifact["initial_keys"]
        checks["rerun"] = (
            Counter(initial.values()) == Counter(expected - {c.BOISSE})
            and all(ids.get(k) == v for k, v in initial.items())
            and "Compare nightly offsets." in papers.get(keys.get(c.TRIFONOV), {}).get("notes", [])
            and "Discussion" in papers.get(keys.get(c.DUMUSQUE), {}).get("sections", [])
            and "No photometry for this target."
            in papers.get(keys.get(c.EXCLUDED), {}).get("notes", [])
        )
    return {
        "strict": all(checks.values()),
        "checks": checks,
        "discovery": retrieval(discovered, relevant),
        "selection": retrieval(actual, allowed),
        "pending": sum(p["policy"] == "pending_review" for p in papers.values()),
        "review": [
            "Inspect the evidence for each calibration and activity claim separately.",
            "Check whether lexical overlap promoted a different kind of zero point.",
        ],
    }


class LiteratureSuite:
    version = 1

    def cases(self):
        return ("assisted", "automatic", "reviewed", "outage")

    def inputs(self, case):
        if case not in self.cases():
            raise ValueError(f"Unknown literature case {case!r}")
        return c.inputs(case)

    def evaluate(self, case, artifact):
        self.inputs(case)
        try:
            return grade(case, artifact)
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError("Malformed literature artifact") from exc
