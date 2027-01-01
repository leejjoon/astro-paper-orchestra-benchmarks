import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters.scicollab.attribution import SCHEMAS, messages
from adapters.score_synthesis import collect_saved, packet, paired
from benchmarks.__main__ import fingerprint
from benchmarks.catalog import registered
from benchmarks.related_work.library import eligible
from benchmarks.related_work.synthesis import PROMPTS, RELATION, VALUES, adjudicate


class SynthesisTests(unittest.TestCase):
    def setUp(self):
        self.suite = registered()["related-work.synthesis"]
        self.good = json.loads((Path(__file__).parent / "fixtures/synthesis.json").read_text())
        self.files = self.suite.inputs("aperture-a")

    def test_selection_changes_only_policy_and_inverts_relation(self):
        self.assertEqual(len(self.suite.cases()), 4)
        for name in self.suite.cases():
            files = self.suite.inputs(name)
            other = name[:-1] + ("a" if name.endswith("b") else "b")
            pair = self.suite.inputs(other)
            self.assertNotEqual(fingerprint(files), fingerprint(pair))
            self.assertEqual([k for k in files if files[k] != pair[k]], ["policy.json"])
            self.assertNotEqual(RELATION[name], RELATION[other])
            papers, sources = eligible(files)
            request = messages(files, sources, "writer", papers)
            payload = json.loads(request[1]["content"].splitlines()[-1])
            self.assertEqual(len(payload["required_keys"]), 2)
            self.assertEqual(
                set(payload), {"intro_related_work_plan", "guidelines", "passages", "required_keys"}
            )
            for key, policy in json.loads(files["policy.json"]).items():
                if policy == "excluded":
                    self.assertNotIn(key, str(request))
                    self.assertNotIn("ref-" + key.lower(), str(request))
                elif policy == "must_cite":
                    self.assertIn(key, payload["required_keys"])
                    text = sources["ref-" + key.lower()]["text"]
                    for part in VALUES[key]:
                        self.assertIn(part, text)

    def test_pass_and_near_misses(self):
        self.assertTrue(self.suite.evaluate("aperture-a", self.good)["strict"])
        self.assertFalse(self.suite.evaluate("aperture-b", self.good)["strict"])
        for index, field, value, check in [
            (
                0,
                "text",
                "The Birch transit depth fell from 610 ppm to 940 ppm as the aperture widened.",
                "measurements",
            ),
            (
                0,
                "text",
                "In Birch the transit depth changed from 940 ppm to 430 ppm.",
                "measurements",
            ),
            (0, "text", "Birch depths changed from 940 percent to 610 percent.", "measurements"),
            (0, "evidence_ids", ["ref-birch", "ref-cedar"], "measurements"),
            (0, "evidence_ids", ["ref-maple"], "links"),
            (1, "kind", "author", "links"),
            (
                1,
                "text",
                "Similarly the Cedar depth rose from 520 ppm to 760 ppm.",
                "comparison_cue",
            ),
            (2, "evidence_ids", ["ref-gap"], "context"),
            (
                2,
                "text",
                "In a crowded field, light from a steady neighbor may dilute a transit as the aperture widens.",
                "reuse",
            ),
            (3, "evidence_ids", [], "links"),
            (5, "evidence_ids", ["p-937c3b4f99b4"], "author_plan"),
        ]:
            with self.subTest(value=value):
                draft = copy.deepcopy(self.good)
                draft["related_work"][index][field] = value
                result = self.suite.evaluate("aperture-a", draft)
                self.assertFalse(result["checks"][check], result)
                self.assertFalse(result["strict"])

    def test_velocity_units_and_precision(self):
        files = self.suite.inputs("velocity-a")
        _, sources = eligible(files)
        author = [ref for ref in sources if ref.startswith("p-")]
        draft = copy.deepcopy(self.good)
        draft["introduction"][0]["evidence_ids"] = author[:1]
        draft["related_work"][-1]["evidence_ids"] = author[1:]
        first, second = draft["related_work"][:2]
        first["evidence_ids"] = ["ref-dune"]
        second.update(
            text="Likewise Reef scatter fell from 7.5 m/s to 4.1 m/s.", evidence_ids=["ref-reef"]
        )
        for unit, expected in [
            ("m/s", True),
            ("m s⁻¹", True),
            ("m s^-1", True),
            ("m s−1", True),
            ("km s⁻¹", False),
            ("ms⁻¹", False),
            ("m/s²", False),
            ("m s⁻²", False),
        ]:
            first["text"] = f"Dune scatter fell from 6.2 {unit} to 3.8 {unit}."
            checks = self.suite.evaluate("velocity-a", draft)["checks"]
            self.assertEqual(checks["measurements"], expected, unit)
        first["text"] = "Dune scatter fell from 6.20 m s⁻¹ to 3.8 m s⁻¹."
        self.assertFalse(self.suite.evaluate("velocity-a", draft)["checks"]["measurements"])

    def test_following_comparison_must_cite_both_papers(self):
        related = self.good["related_work"]
        related[1]["text"] = "The Cedar depth rose from 520 ppm to 760 ppm."
        comparison = {
            "kind": "literature",
            "text": "The two fields exhibit opposite changes.",
            "evidence_ids": ["ref-birch"],
        }
        related.insert(2, comparison)

        def cue():
            return self.suite.evaluate("aperture-a", self.good)["checks"]["comparison_cue"]

        self.assertFalse(cue())
        comparison["evidence_ids"].append("ref-cedar")
        self.assertTrue(cue())
        related[2], related[3] = related[3], related[2]
        self.assertFalse(cue())

    def test_replay_requires_explicit_opt_in_and_still_checks_inputs(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("adapters.score_synthesis.tasks", return_value=[]),
        ):
            root = Path(tmp)
            manifest = {"suite": "synthesis", "version": 1, "models": []}
            (root / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                collect_saved(root, root)
            self.assertEqual(collect_saved(root, root, rescore=True), ({}, {}))
            manifest["suite"] = "attribution"
            (root / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                collect_saved(root, root, rescore=True)

    def test_independent_review_can_reject_fluent_but_false_prose(self):
        ratings = dict.fromkeys(PROMPTS, True)
        for i, change, failed in [
            (
                0,
                "In Birch the narrow aperture gave 610 ppm and the wide aperture gave 940 ppm.",
                "evidence",
            ),
            (
                2,
                "An eclipsing companion definitely caused the observed increase.",
                "interpretation",
            ),
            (5, "We present the first resolved images of the dimming star.", "motivation"),
        ]:
            draft = copy.deepcopy(self.good)
            draft["related_work"][i]["text"] = change
            result = self.suite.evaluate("aperture-a", draft)
            # The surface checks alone cannot certify meaning.
            self.assertTrue(result["strict"])
            self.assertFalse(adjudicate(result, {**ratings, failed: False})["combined"])
        with self.assertRaises(ValueError):
            adjudicate(result, {"comparison": True})

    def test_malformed_inputs(self):
        for bad in (None, {}, [], {**self.good, "introduction": []}, {**self.good, "ratings": {}}):
            with self.assertRaises(ValueError):
                self.suite.evaluate("aperture-a", bad)
        with self.assertRaises(ValueError):
            self.suite.inputs("invalid")

    def test_blind_review_and_replay(self):
        _, sources = eligible(self.files)
        job = ("writer", "aperture-a", fingerprint(self.files), [], sources)
        item = {
            "role": "writer",
            "case": "aperture-a",
            "inputs_sha256": job[2],
            "seconds": 1,
            "status": "COMPLETED",
            "reply": {"model": "example", "json": self.good},
            "request": {"runId": "m1", "messages": [], "responseSchema": SCHEMAS["writer"]},
        }
        result, blind = packet(job, item, "m1", "example")
        self.assertEqual(set(blind), {"draft", "passages", "brief"})
        self.assertNotIn("ref-maple", blind["passages"])
        self.assertNotIn("aperture-a", str(blind))
        edited = copy.deepcopy(item)
        edited["reply"]["json"]["related_work"][0]["text"] = "A different claim."
        other, _ = packet(job, edited, "m1", "example")
        self.assertNotEqual(other["review_id"], result["review_id"])
        for key, value in [("inputs_sha256", "other"), ("case", "velocity-a")]:
            with self.assertRaises(ValueError):
                packet(job, {**item, key: value}, "m1", "example")
        stopped, blind = packet(job, {**item, "status": "LENGTH"}, "m1", "example")
        self.assertIsNone(blind)
        self.assertNotIn("review_id", stopped)

    def test_pair_requires_both_readings(self):
        cases = {name: {"review": {"comparison": True}} for name in self.suite.cases()}
        self.assertEqual(paired(cases)["correct_pairs"], 2)
        cases["aperture-b"] = {"status": "LENGTH"}
        cases["velocity-a"]["review"]["comparison"] = False
        summary = paired(cases)
        self.assertEqual(summary["correct_pairs"], 0)
        self.assertEqual(summary["complete_pairs"], 1)
        self.assertEqual(summary["incomplete_pairs"], 1)
