import json
import unittest
from types import SimpleNamespace as NS

from adapters.scicollab.attribution import messages, select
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
