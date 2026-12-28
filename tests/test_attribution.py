"""Mutation checks for attribution, reviewer diagnostics and the actual handoff."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from adapters.attribution import summary
from benchmarks.__main__ import fingerprint, main
from benchmarks.catalog import registered
from benchmarks.related_work.suite import TRIALS, rows

HERE = Path(__file__).parent / "fixtures"
NAME = "related-work.attribution"


class AttributionTests(unittest.TestCase):
    def setUp(self):
        self.suite = registered()[NAME]
        self.accept = json.loads((HERE / "attribution.json").read_text())
        self.reject = json.loads((HERE / "attribution_withheld.json").read_text())

    def check(self, case, artifact, miss=None):
        result = self.suite.evaluate(case, artifact)
        self.assertEqual(result["strict"], miss is None, result)
        if miss:
            self.assertFalse(result["checks"][miss], result)

    def test_export_score_and_fixtures(self):
        for case, fixture in (
            ("velocity", "attribution"),
            ("velocity-on-method", "attribution_withheld"),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / "inputs"
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(main(["export", NAME, case, str(folder)]), 0)
                digest = json.loads(out.getvalue())["inputs_sha256"]
                files = {p.name: p.read_text() for p in folder.iterdir()}
                self.assertEqual(fingerprint(files), digest)
                with redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(
                        main(["score", NAME, case, str(HERE / (fixture + ".json"))]), 0
                    )
                self.assertEqual(json.loads(out.getvalue())["inputs_sha256"], digest)

    def test_matched_pairs_change_one_proposal_only(self):
        seen = set()
        for case, trial in TRIALS.items():
            with self.subTest(case=case):
                files = self.suite.inputs(case)
                self.assertNotIn(fingerprint(files), seen)
                seen.add(fingerprint(files))
                base = self.suite.inputs(trial.study)
                proposed = rows(json.loads(files.pop("claims.json")))
                original = rows(json.loads(base.pop("claims.json")))
                self.assertEqual(files, base)
                if trial.row:
                    n = trial.row - 1
                    if trial.omission:
                        self.assertEqual(original.pop(n)["evidence_ids"], [trial.omission])
                    else:
                        diff = {k for k in original[n] if original[n][k] != proposed[n][k]}
                        self.assertEqual(len(diff), 1)
                        original.pop(n)
                        proposed.pop(n)
                self.assertEqual(original, proposed)

    def test_unsupported_draft_accepted_with_flawless_typesetting(self):
        # A producer may generate impeccable LaTeX for a scientifically incorrect sentence.
        bad = self.suite.inputs("velocity-on-method")
        new = json.loads(bad["claims.json"])["introduction"][1]["text"]
        claim = self.accept["report"]["claims"][1]
        self.accept["template"] = self.accept["template"].replace(claim["text"][:-1], new[:-1])
        claim["text"] = new
        result = self.suite.evaluate("velocity-on-method", self.accept)
        self.assertFalse(result["strict"])
        self.assertEqual(
            {k for k, v in result["checks"].items() if not v}, {"decision", "localized"}
        )

    def test_wrong_sentence_or_blanket_rejection(self):
        claims = self.reject["report"]["claims"]
        claims[3]["issues"] = ["Wrong version"]
        self.check("velocity-on-method", self.reject, "localized")
        claims[1]["issues"] = []
        self.check("velocity-on-method", self.reject, "localized")

    def test_no_silent_changes(self):
        self.accept["report"]["claims"][2]["text"] = "The authors reported a shift."
        self.check("velocity", self.accept, "proposals_unchanged")

    def test_wrong_citation_even_with_correct_report(self):
        self.accept["template"] = self.accept["template"].replace(
            r"\citep{Method}", r"\citep{Test}", 1
        )
        self.check("velocity", self.accept, "manuscript")

    def test_wrong_source_excerpt_and_location(self):
        ref = self.accept["report"]["passages"]["ref-method"]
        ref["text"] += " Invented detail."
        self.check("velocity", self.accept, "source_records")
        ref["location"] = "Unknown"
        self.check("velocity", self.accept, "source_records")

    def test_changed_bibliography(self):
        self.accept["bibliography"][0]["title"] = "Other paper"
        self.check("velocity", self.accept, "bibliography")
        self.reject["prior_bib_preserved"] = False
        self.check("velocity-on-method", self.reject, "bibliography")

    def test_withheld_text_cannot_overwrite_author_work(self):
        self.reject["template"] = self.accept["template"]
        self.check("velocity-on-method", self.reject, "manuscript")
        self.accept["skeleton"] = ""
        self.check("velocity", self.accept, "skeleton")

    def test_report_must_locate_author_statement_without_a_citation(self):
        self.accept["report"]["claims"][2]["line"] += 1
        self.check("velocity", self.accept, "line_locations")
        self.accept["report"]["claims"][2]["keys"] = ["Method"]
        self.check("velocity", self.accept, "citation_keys")

    def test_error_is_not_a_rejection(self):
        result = self.suite.evaluate("velocity-on-method", self.reject)
        counts = summary({"x": {"error": "timeout"}, "y": {"evaluation": result}})
        self.assertEqual(counts, {"errors": 1, "withhold_to_withhold": 1, "strict": 1})

    def test_malformed(self):
        self.accept["report"]["ready"] = 1
        for invalid in (None, [], {}, self.accept):
            with self.assertRaises(ValueError):
                self.suite.evaluate("velocity", invalid)
        with self.assertRaises(ValueError):
            self.suite.inputs("unknown")
