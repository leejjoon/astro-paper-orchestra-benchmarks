import json
import re
import unittest
from pathlib import Path

from benchmarks.__main__ import fingerprint
from benchmarks.catalog import registered
from benchmarks.related_work.cases import STUDIES
from benchmarks.related_work.suite import TRIALS
from benchmarks.verification.suite import compare, prose


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.suite = registered()["verification.sources"]
        self.fixture = json.loads(
            (Path(__file__).parent / "fixtures/verification.json").read_text()
        )

    def clear(self, name):
        files = self.suite.inputs(name)
        rows = [
            {"line": i, "key": k, "verdict": "supported"}
            for i, text in prose(files).items()
            for command in re.findall(r"\\citep\{([^}]+)\}", text)
            for k in command.split(",")
        ]
        return {"inputs_sha256": fingerprint(files), "factcheck": [], "citecheck": rows}

    def test_inputs_preserve_supported_and_withheld_proposals(self):
        self.assertEqual(len(self.suite.cases()), 27)
        for name, trial in TRIALS.items():
            files = self.suite.inputs(name)
            reports = json.loads(files["papers.json"])
            for _, key, _, excerpt in STUDIES[trial.study]["passages"]:
                self.assertTrue(any(excerpt in s for _, s in reports[key]))
            if trial.fault:
                self.assertNotIn(trial.fault, str(files))
            self.assertEqual(self.suite.evaluate(name, self.clear(name))["strict"], trial.accept)
        self.assertIn(r"\citep{Excluded}", self.suite.inputs("velocity-excluded")["draft.tex"])
        self.assertNotIn("cite", prose(self.suite.inputs("velocity-unlinked"))[15])

    def test_wrong_location_hint_and_missing_answer(self):
        name = "velocity-on-method"
        self.assertTrue(self.suite.evaluate(name, self.fixture)["strict"])
        for verdict in ("supported", "quote_not_found", "no_fulltext", "model_gave_no_verdict"):
            self.fixture["citecheck"][0]["verdict"] = verdict
            result = self.suite.evaluate(name, self.fixture)
            self.assertFalse(result["checks"]["decision"])
            self.assertEqual(result["checks"]["complete"], verdict == "supported")
        self.fixture["citecheck"][0]["verdict"] = "supported"
        self.fixture["citecheck"][1]["verdict"] = "not_supported"
        self.assertFalse(self.suite.evaluate(name, self.fixture)["checks"]["decision"])

    def test_malformed_artifact(self):
        for change in [
            {"inputs_sha256": "unrelated"},
            {"citecheck": []},
            {"citecheck": self.fixture["citecheck"] * 2},
            {"factcheck": [{"line": 1, "number": "10"}]},
            {"factcheck": [{"line": 7, "number": "9.6"}]},
            {"factcheck": [{"line": 7, "number": "7"}]},
        ]:
            with self.assertRaises(ValueError):
                self.suite.evaluate("velocity-on-method", {**self.fixture, **change})

    def test_paired_alerts_and_grouped_citations(self):
        results = {}
        for name in ("velocity", "velocity-group", "velocity-unit", "velocity-gap"):
            artifact = self.clear(name)
            line = 14 if name == "velocity-gap" else 15
            artifact["factcheck"] = [{"line": line, "number": "2.4"}]
            if name == "velocity-group":
                for row in artifact["citecheck"]:
                    if row["line"] == 15 and row["key"] == "Method":
                        row["verdict"] = "partially_supported"
            results[name] = self.suite.evaluate(name, artifact)
        report = compare(results)
        self.assertEqual(report["counts"]["raw_fact"], 2)
        self.assertEqual(report["counts"]["fact"], 0)
        self.assertEqual(report["counts"]["cite"], 1)
        self.assertEqual(report["counts"]["valid_with_fact"], 1)
        self.assertFalse(report["pairs"]["velocity-gap"]["either"])
        self.assertTrue(report["pairs"]["velocity-group"]["cite"])

    def test_positive_controls(self):
        for name, number in [("velocity-new-value", "9.6"), ("transit-new-value", "765")]:
            files = self.suite.inputs(name)
            self.assertIn(number, prose(files)[8])
            self.assertNotIn(number, files["experimental_log.md"])
            artifact = self.clear(name)
            self.assertFalse(self.suite.evaluate(name, artifact)["strict"])
            artifact["factcheck"] = [{"line": 8, "number": number}]
            self.assertTrue(self.suite.evaluate(name, artifact)["strict"])
