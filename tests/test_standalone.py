"""Public entry points and data checks using only synthetic artifacts."""

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from adapters.scicollab.run import worker_digest
from benchmarks.__main__ import main
from benchmarks.catalog import STAGES, registered
from benchmarks.outline.materials import inventory

FIXTURES = Path(__file__).parent / "fixtures"


class StandaloneTests(unittest.TestCase):
    def cli(self, *args):
        with redirect_stdout(io.StringIO()) as output:
            status = main(list(map(str, args)))
        return status, output.getvalue()

    def test_catalog(self):
        code, text = self.cli("list")
        self.assertEqual(code, 0)
        for stage in STAGES:
            self.assertIn(stage + " [", text)
        for key, suite in registered().items():
            self.assertIn(key, text)
            self.assertIn(key.split(".")[0], STAGES)
            self.assertGreater(suite.version, 0)
            self.assertTrue(suite.cases())
            for case in suite.cases():
                self.assertTrue(suite.inputs(case))

    def test_export_and_score(self):
        for key, case, file in [
            ("materials.inventory", "velocity", "materials.json"),
            ("outline.short", "spectra", "outline.json"),
            ("outline.extended", "continuum", "continuum.json"),
        ]:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "inputs"
                _, receipt = self.cli("export", key, case, dest)
                names = {"idea.md", "experimental_log.md", "figures_info.json"}
                if key.startswith("outline"):
                    names.update(["guidelines.md", "template.tex"])
                self.assertEqual({p.name for p in dest.iterdir()}, names)
                code, result = self.cli("score", key, case, FIXTURES / file)
                self.assertEqual(code, 0)
                self.assertEqual(
                    json.loads(receipt)["inputs_sha256"], json.loads(result)["inputs_sha256"]
                )
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    self.cli("export", key, case, dest)

    def test_invalid_and_failing_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "candidate.json"
            for text in ("{", "{}", "null"):
                path.write_text(text)
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                    self.cli("score", "outline.extended", "band", path)
                self.assertEqual(error.exception.code, 2)
            path.write_text(
                (FIXTURES / "band.json")
                .read_text()
                .replace("Which passband was used?", "What was missing?")
            )
            code, data = self.cli("score", "outline.extended", "band", path)
            self.assertEqual(code, 1)
            self.assertFalse(json.loads(data)["evaluation"]["checks"]["metadata"])

    def test_independent_inventory_criteria(self):
        suite = registered()["materials.inventory"]
        for case in suite.cases():
            files = suite.inputs(case)
            report = inventory(
                idea=files["idea.md"],
                experimental_log=files["experimental_log.md"],
                user_figures=json.loads(files["figures_info.json"]),
            )
            self.assertTrue(suite.evaluate(case, report)["strict"])
            if case == "missing":
                report["questions"] = []
            elif case == "velocity":
                report["measurements"][0]["value"] = "2.40"
            elif case == "stacking":
                report["measurements"][0]["passageId"] = report["measurements"][1]["passageId"]
            else:
                report["measurements"][0]["value"] = "9"
            self.assertFalse(suite.evaluate(case, report)["strict"])

    def test_worker_digest_requires_application(self):
        with patch.dict("os.environ", {"PAPER_ORCHESTRA_ROOT": ""}), self.assertRaises(ValueError):
            worker_digest()

    def test_published_counts(self):
        with (FIXTURES.parents[1] / "results/outline-2026-12.csv").open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(sum(int(r["attempts"]) for r in rows), 870)
        for r in rows:
            self.assertLessEqual(int(r["passed"]), int(r["produced"]))
            self.assertEqual(
                int(r["attempts"]),
                sum(
                    int(r[k])
                    for k in ("produced", "length_stops", "validation_failures", "other_failures")
                ),
            )
