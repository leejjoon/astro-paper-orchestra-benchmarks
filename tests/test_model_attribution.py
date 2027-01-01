import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from adapters.scicollab.attribution import SCHEMAS, messages, select
from adapters.score_attribution import compare, score_model, verdict, writing_metrics
from benchmarks.related_work.cases import author_sources
from benchmarks.related_work.suite import AttributionSuite


class CollectionTests(unittest.TestCase):
    def test_writers_never_see_proposals(self):
        suite = AttributionSuite()
        files = suite.inputs("velocity")
        sources = author_sources(files)
        request = messages(files, sources, "Write")
        self.assertEqual(request, messages(suite.inputs("velocity-sign"), sources, "Write"))
        self.assertNotIn("claims", json.loads(request[1]["content"].splitlines()[-1]))

    def test_blind_review(self):
        files = AttributionSuite().inputs("transit-unit")
        request = messages(files, author_sources(files))
        payload = json.loads(request[1]["content"])
        self.assertEqual(
            set(payload),
            {"intro_related_work_plan", "guidelines", "passages", "required_keys", "claims"},
        )
        self.assertEqual(payload["claims"][2]["row"], 3)
        self.assertIn("percent", payload["claims"][2]["text"])
        self.assertNotIn("transit-unit", str(request))

    def test_internal_only(self):
        cfg = NS(model="test", input_nanos=0, output_nanos=0, structured_output=True)
        provider = NS(is_mock=False, config=NS(external=False, models=[cfg]))
        self.assertEqual(list(select([provider], ["test"])), [(provider, cfg)])
        for target, attr, value in [
            (provider, "is_mock", True),
            (provider.config, "external", True),
            (cfg, "input_nanos", 1),
            (cfg, "output_nanos", 1),
            (cfg, "structured_output", False),
        ]:
            before = getattr(target, attr)
            setattr(target, attr, value)
            with self.assertRaises(ValueError):
                list(select([provider], ["test"]))
            setattr(target, attr, before)
        with self.assertRaises(ValueError):
            list(select([provider], ["test", "test"]))


def reject(row, ref="ref-test"):
    return {
        "decision": "withhold",
        "issues": [{"row": row, "passage_id": ref, "reason": "Check attribution."}],
    }


class ScoringTests(unittest.TestCase):
    def test_verbatim_only_against_linked_text(self):
        sources = {"a": {"text": "One observation."}, "b": {"text": "Two observations."}}
        report = {
            "ready": False,
            "issues": [],
            "claims": [
                {"text": "One\u202fobservation.", "evidence_ids": ["a"]},
                {"text": "Two observations.", "evidence_ids": ["a"]},
                {"text": "One observation.", "evidence_ids": ["unknown"]},
            ],
        }
        metrics = writing_metrics(report, sources)
        self.assertEqual(metrics["verbatim_rows"], [1])
        self.assertEqual(metrics["unused_passages"], ["b"])
        self.assertFalse(metrics["ready"])

    def test_exact_localization(self):
        self.assertTrue(verdict("transit-swap", reject(8))["localized"])
        self.assertFalse(verdict("transit-swap", reject(3))["localized"])
        blanket = reject(8)
        blanket["issues"].extend(reject(3)["issues"])
        self.assertFalse(verdict("transit-swap", blanket)["localized"])
        self.assertTrue(verdict("velocity-gap", reject(0, "ref-gap"))["localized"])
        self.assertFalse(verdict("velocity-gap", reject(0, "ref-limit"))["localized"])

    def test_invalid_verdict(self):
        for answer in (
            reject(-1),
            reject(10),
            reject(2, " "),
            reject(True),
            {"decision": "withhold", "issues": []},
            {"decision": "accept", "issues": None},
            {**reject(2), "decision": "accept"},
        ):
            with self.assertRaises(ValueError):
                verdict("velocity", answer)

    def test_rules_first_includes_false_alarms(self):
        accept = {"observed": "accept", "checks": {"localized": False}}
        withhold = {"observed": "withhold", "checks": {"localized": True}}
        rules = {
            "transit-paraphrase": {**withhold, "checks": {"localized": False}},
            "velocity-unit": withhold,
            "transit-swap": accept,
            "transit-sample": accept,
        }
        model = {
            "transit-paraphrase": {"accepted": True, "localized": True},
            "transit-swap": verdict("transit-swap", reject(8)),
        }
        counts = compare(rules, model)
        self.assertEqual(counts["rules"]["missed"], 2)
        self.assertEqual(counts["model"]["unresolved"], 2)
        self.assertEqual(counts["model"]["kept"], 1)
        hybrid = counts["hybrid"]
        self.assertEqual(hybrid["unresolved"], 1)
        self.assertEqual(hybrid["false_alarm"], 1)
        self.assertEqual(hybrid["additional"], 1)
        self.assertEqual(hybrid["additional_localized"], 1)
        self.assertEqual(hybrid["correct_and_localized"], 2)

    def test_offline_replay_rejects_drift_and_counts_length_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            job = ("reviewer", "transit", "digest", [], {})
            item = {
                "role": "reviewer",
                "case": "transit",
                "inputs_sha256": "digest",
                "request": {
                    "messages": [],
                    "runId": root.name,
                    "responseSchema": SCHEMAS["reviewer"],
                },
                "status": "LENGTH",
                "seconds": 2,
                "reply": {"model": "test", "outputTokens": 128},
            }
            path = root / "reviewer-transit.json"
            path.write_text(json.dumps(item))
            result = score_model(root, "test", [job], {})
            self.assertEqual(result["statuses"], {"reviewer-LENGTH": 1})
            self.assertEqual(result["usage"]["outputTokens"], 128)
            self.assertEqual(result["reviews"], {})
            for key in ("case", "role", "inputs_sha256"):
                path.write_text(json.dumps({**item, key: "changed"}))
                with self.assertRaises(ValueError):
                    score_model(root, "test", [job], {})
            item["request"]["messages"].append({"role": "user", "content": "extra hints"})
            path.write_text(json.dumps(item))
            with self.assertRaises(ValueError):
                score_model(root, "test", [job], {})
