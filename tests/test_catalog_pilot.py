"""Provider comparisons must work offline and keep discovery separate from direct lookups."""

import json
import unittest

from adapters.catalog_pilot import (
    DIRECT,
    SOURCES,
    enrich,
    enrichment_inputs,
    index,
    metrics,
    select_pages,
)
from benchmarks.literature import cases as c


def lookup(doi, *rows):
    return {"kind": "identifier", "query": "doi:" + doi, "rows": list(rows)}


class CatalogPilotTests(unittest.TestCase):
    def test_cli_enrichment_leaves_initial_search_untouched(self):
        initial = {DIRECT[0]: [{"doi": c.TRIFONOV}], DIRECT[1]: [{"doi": c.BOISSE}]}
        ads = {"doi": c.TRIFONOV, "abstract": "Study"}
        other = {"doi": c.DUMUSQUE, "abstract": "Other"}
        pages = {"ads": {"q": [ads, ads, other]}, "s2": {"q": []}}
        files = enrichment_inputs(initial, pages, "ads-first")
        catalog = json.loads(files["catalog.json"])
        self.assertEqual(initial, catalog["search"])
        self.assertEqual(json.loads(files["scenario.json"])["enrich_abstracts"], "ads-first")
        self.assertEqual(
            catalog["enrichment"]["ads"], {"doi:" + c.TRIFONOV: [ads], "doi:" + c.BOISSE: []}
        )
        self.assertEqual(catalog["enrichment"]["s2"]["doi:" + c.TRIFONOV], [])

    def test_lookups_never_seed_searches(self):
        row = {"externalIds": {"DOI": c.DUMUSQUE.upper()}, "abstract": "Study"}
        pages, outcomes = index({"requests": [lookup(c.DUMUSQUE, row), lookup(c.BOISSE, row)]})
        self.assertEqual(pages, {})
        self.assertEqual(outcomes, {c.DUMUSQUE: "abstract", c.BOISSE: "unresolved"})

    def test_missing_page_is_not_an_empty_page(self):
        a, b = DIRECT
        pages, _ = index(
            {
                "requests": [
                    {"kind": "search", "query": a, "rows": []},
                    {"kind": "search", "query": b, "attempts": [{"status": 429}]},
                ]
            }
        )
        sources = {"ads": {a: [1], b: [2]}, "s2": pages}
        self.assertIsNone(select_pages(sources, SOURCES, DIRECT))
        pages[b] = [3]
        self.assertEqual(select_pages(sources, SOURCES, DIRECT), {a: [1], b: [2, 3]})

    def test_enrich_only_blank_exact_unambiguous_match(self):
        row = {"externalIds": {"DOI": c.DUMUSQUE.upper()}, "abstract": "Evidence"}
        other = {"doi": c.BOISSE, "abstract": "Other"}
        original = {
            "q": [{"doi": c.DUMUSQUE}, {"doi": c.DUMUSQUE, "abstract": "Keep"}, {"doi": c.BOISSE}]
        }
        batch = {"a": [row, other], "b": [row, dict(other, abstract="Conflict")]}
        pages = enrich(original, batch)
        self.assertEqual([p.get("abstract") for p in pages["q"]], ["Evidence", "Keep", None])
        self.assertNotIn("abstract", original["q"][0])
        self.assertEqual(
            enrich(original, {"q": [{"doi": "10.0000/unrelated", "abstract": "Other"}]}), original
        )

    def test_non_doi_papers_are_retained_and_exports_checked(self):
        pages = {"q": [{"paperId": "one"}, {"externalIds": {"DOI": c.DUMUSQUE.upper()}}]}
        papers = {
            "one": {
                "ids": ["s2:one"],
                "eligible": False,
                "abstract": "",
                "policy": "pending_review",
            },
            "two": {
                "ids": ["doi:" + c.DUMUSQUE],
                "eligible": True,
                "abstract": "Study",
                "policy": "may_cite",
            },
        }
        result = {
            "reading_list": {"papers": papers, "requests": [{"status": "ok"}]},
            "citation_map": {"two": {}},
            "bibliography": [{"key": "two", "doi": c.DUMUSQUE}],
        }
        summary = metrics(pages, result)
        self.assertEqual(summary["recorded"], 2)
        self.assertEqual(summary["selected_targets"], [c.DUMUSQUE])
        result["bibliography"][0]["doi"] = c.BOISSE
        with self.assertRaises(ValueError):
            metrics(pages, result)
