"""Known-good and single-error reading lists, without a producer or network."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from adapters.crossref import normalize, references, summarize
from benchmarks.__main__ import main
from benchmarks.catalog import registered
from benchmarks.literature import cases as c
from benchmarks.literature.suite import doi

FIXTURE = Path(__file__).parent / "fixtures/literature.json"


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.suite = registered()["literature.discovery"]
        self.artifact = json.loads(FIXTURE.read_text())
        self.report = self.artifact["reading_list"]
        self.papers = self.report["papers"]

    def paper(self, ref):
        return next(p for p in self.papers.values() if doi(p) == ref)

    def miss(self, check, case="assisted"):
        result = self.suite.evaluate(case, self.artifact)
        self.assertFalse(result["strict"])
        self.assertFalse(result["checks"][check])

    def test_receipt_and_no_answer_file(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("urllib.request.urlopen", side_effect=AssertionError),
        ):
            target = Path(folder) / "inputs"
            with redirect_stdout(io.StringIO()) as export:
                self.assertEqual(
                    main(["export", "literature.discovery", "assisted", str(target)]), 0
                )
            with redirect_stdout(io.StringIO()) as score:
                self.assertEqual(
                    main(["score", "literature.discovery", "assisted", str(FIXTURE)]), 0
                )
            self.assertEqual(
                json.loads(export.getvalue())["inputs_sha256"],
                json.loads(score.getvalue())["inputs_sha256"],
            )
            self.assertFalse((target / "expected.json").exists())
            self.assertNotIn("decisions.yaml", self.suite.inputs("assisted"))
            self.assertIn("decisions.yaml", self.suite.inputs("reviewed"))

    def test_retrieval_is_not_author_permission(self):
        report = self.suite.evaluate("assisted", self.artifact)
        self.assertTrue(report["strict"])
        self.assertEqual(report["discovery"]["hits"], 3)
        self.assertEqual(report["selection"]["candidates"], 1)
        self.paper(c.DUMUSQUE)["eligible"] = True
        self.miss("selection")

    def test_duplicate_discovery_must_retain_both_queries(self):
        self.paper(c.TRIFONOV)["sources"].pop()
        self.miss("provenance")

    def test_repeated_identity(self):
        self.papers["duplicate"] = {**self.paper(c.COFFINET), "key": "duplicate"}
        self.miss("unique_records")

    def test_title_swap(self):
        self.paper(c.DUMUSQUE)["title"] = self.paper(c.COFFINET)["title"]
        self.miss("identities")

    def test_cutoff(self):
        self.paper(c.FUTURE)["issues"] = []
        self.miss("cutoff")

    def test_policy(self):
        self.paper(c.EXCLUDED)["policy"] = "may_cite"
        self.miss("decisions")

    def test_required_note(self):
        self.paper(c.CERSULLO)["notes"] = []
        self.miss("required")

    def test_bib_must_match_even_with_same_key(self):
        self.artifact["bibliography"][0]["doi"] = c.EXCLUDED
        self.miss("exports")

    def test_failed_versus_empty(self):
        self.report["requests"].append({"query": c.FAILED, "status": "failed"})
        self.assertTrue(self.suite.evaluate("outage", self.artifact)["strict"])
        self.report["requests"][-1]["status"] = "no_matches"
        self.miss("search_outcomes", "outage")

    def test_automatic_near_miss(self):
        self.report["mode"] = "automatic"
        for ref in (c.TRIFONOV, c.COFFINET, c.DUMUSQUE):
            p = self.paper(ref)
            p.update(policy="may_cite", eligible=True)
            self.artifact["citation_map"][p["key"]] = {
                "title": p["title"],
                "citation_key": p["key"],
                "policy": "may_cite",
            }
            self.artifact["bibliography"].append({"key": p["key"], "doi": ref})
        self.assertTrue(self.suite.evaluate("automatic", self.artifact)["strict"])
        self.paper(c.DISTRACTOR)["eligible"] = True
        self.miss("selection", "automatic")

    def test_malformed(self):
        for obj in (None, {}, [], {"reading_list": self.report}):
            with self.assertRaises(ValueError):
                self.suite.evaluate("assisted", obj)
        self.paper(c.COFFINET)["eligible"] = 1
        with self.assertRaises(ValueError):
            self.suite.evaluate("assisted", self.artifact)

    def test_catalog_normalization_and_unresolved_titles(self):
        row = {
            "DOI": c.TRIFONOV,
            "published": {"date-parts": [[2020, 4]]},
            "title": ["<i>Calibration</i>"],
            "reference": [{}, {"DOI": c.DUMUSQUE}] * 12,
        }
        self.assertEqual(normalize(row)["title"], "Calibration")
        self.assertEqual(len(references(row)), 10)
        pages = {"search": {"query": [normalize(row), {"doi": c.DUMUSQUE}]}, "citation": {}}
        data = {
            "reading_list": {
                "requests": [{"status": "ambiguous", "candidates": [self.paper(c.DUMUSQUE)]}],
                "papers": {"one": self.paper(c.TRIFONOV)},
                "problems": [],
            },
            "bibliography": [],
        }
        result = summarize({"catalog.json": json.dumps(pages)}, data)
        self.assertEqual(result["unresolved"], [c.DUMUSQUE])
        self.assertEqual(result["unique"], 2)
        self.assertEqual(result["recorded"], 1)
        data["reading_list"]["requests"][0]["status"] = "failed"
        with self.assertRaises(ValueError):
            summarize({"catalog.json": json.dumps(pages)}, data)
