"""Offline tests of the fixed correction case and its handoff boundary."""

import csv
import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from adapters.manuscript import inventory, rebuild, save
from benchmarks.__main__ import main
from benchmarks.catalog import registered
from benchmarks.manuscript.experiment import reduce_visits

FIXTURE = Path(__file__).parent / "fixtures/manuscript.json"


class CorrectionTests(unittest.TestCase):
    def setUp(self):
        self.suite = registered()["manuscript.velocity"]
        self.data = json.loads(FIXTURE.read_text())

    def test_export_and_score(self):
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()) as stdout:
            dest = Path(temp) / "case"
            self.assertEqual(main(["export", "manuscript.velocity", "correction", str(dest)]), 0)
            files = {p.name: p.read_text() for p in dest.iterdir()}
            self.assertEqual(set(files), {"observations.csv", "correction.csv"})
            self.assertEqual(files, self.suite.inputs("correction"))
            self.assertEqual(
                json.loads(stdout.getvalue())["inputs_sha256"], self.data["inputs_sha256"]
            )
            self.assertEqual(main(["score", "manuscript.velocity", "correction", str(FIXTURE)]), 0)

    def test_paired_shifts_and_correction(self):
        files = self.suite.inputs("correction")
        visits = list(csv.DictReader(io.StringIO(files["observations.csv"])))
        self.assertEqual(len({v["exposure"] for v in visits}), 8)
        self.assertEqual(files["correction.csv"].splitlines()[1:], ["T2,+0.40"])
        self.assertEqual([v["night2_m_s"] for v in visits if v["exposure"] == "T2"], ["6.11"])
        for corrected in (False, True):
            results = reduce_visits(files, corrected)
            for sample in ("Target", "Comparison"):
                group = [v for v in visits if v["sample"] == sample]
                self.assertEqual(len(group), 4)
                shifts = [
                    float(v["night2_m_s"])
                    - float(v["night1_m_s"])
                    + (0.4 if corrected and v["exposure"] == "T2" else 0)
                    for v in group
                ]
                self.assertAlmostEqual(sum(shifts) / 4, float(results[sample][0]))
                self.assertEqual(results[sample][1], "0.20")
            self.assertEqual(
                results["Residual"],
                ["-0.10" if corrected else "-0.20", f"{math.hypot(0.2, 0.2):.2f}"],
            )

    def test_malformed_or_unrelated_data(self):
        for invalid in (
            None,
            [],
            {},
            {"schemaVersion": True},
            dict(self.data, inputs_sha256="wrong"),
            dict(self.data, approved=None),
            dict(self.data, stale={}),
        ):
            with self.assertRaises(ValueError):
                self.suite.evaluate("correction", invalid)
        with self.assertRaises(ValueError):
            self.suite.evaluate("other", self.data)

    def test_single_faults(self):
        old = self.data["approved"]
        tex = self.data["revised"]["tex"]
        pdf = self.data["rebuilt"]["text"]
        for check, path, wrong in [
            ("decisions", "revised.decisions.rejected", ["line-42"]),
            ("decisions", "approved.decisions.deferred", ["tone"]),
            ("questions", "revised.decisions.resolved", list(old["decisions"]["open_questions"])),
            ("rendered_science", "rebuilt.text", pdf.replace("For Target,", "For Comparison,", 1)),
            (
                "rendered_science",
                "rebuilt.text",
                pdf.replace("Sample Target Comparison", "Sample Comparison Target"),
            ),
            (
                "rendered_science",
                "rebuilt.text",
                pdf.replace("+7.40", "PLACEHOLDER", 1)
                .replace("+7.50", "+7.40", 1)
                .replace("PLACEHOLDER", "+7.50"),
            ),
            ("approved.panels", "approved.panels.b.points.0.value", "+0.20"),
            ("revised.links", "revised.measurements.2.sample", "Target"),
            ("revised.prose", "revised.tex", tex.replace("+7.40", "+7.30", 1)),
            (
                "revised.table",
                "revised.tex",
                tex.replace("& Drift correction &", "& Fixed calibration &"),
            ),
            (
                "revised.qualification",
                "revised.tex",
                tex.replace("consistent with zero", "a detection"),
            ),
            ("revised.no_false_alarms", "revised.warnings", ["erroneous"]),
            ("revised.citation_gaps_visible", "revised.incomplete", 0),
            ("revised.decision_binding", "revised.decisions.output_sha256", "invalid"),
            ("revised.author_text", "revised.tex", tex.replace("We take positive", "Positive")),
            (
                "revised.author_text",
                "revised.tex",
                tex.replace("Time standard: UTC.", "Time standard:~UTC."),
            ),
            ("stale_review_blocked", "stale.blocked", False),
            ("stale_passages", "stale.warnings", self.data["stale"]["warnings"][:-1]),
            ("stale_outline", "stale.outline", []),
            ("only_dependencies", "revised.tex", tex.replace("optical", "radio")),
            ("decisions", "revised.decisions.input_sha256", "wrong"),
            ("questions", "revised.decisions.open_questions", {}),
            ("rollback", "recovered", False),
            ("replacement", "revised.plot_sha256", old["plot_sha256"]),
            ("build", "rebuilt.entries", ["Control"]),
            ("build", "rebuilt.unresolved", ["missing"]),
            ("build", "rebuilt.figure_in_log", False),
            (
                "rendered_science",
                "rebuilt.text",
                self.data["rebuilt"]["text"].replace("0.28", "0.20"),
            ),
            ("reader_trace", "rebuilt.trace.line", 16),
        ]:
            with self.subTest(path=path):
                data = deepcopy(self.data)
                *parents, key = path.split(".")
                node = data
                for name in parents:
                    node = node[int(name) if isinstance(node, list) else name]
                node[key] = wrong
                result = self.suite.evaluate("correction", data)
                self.assertFalse(result["strict"])
                self.assertIn(check, result["failed"])

    def test_packet_rejects_links_before_hashing(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("adapters.manuscript.inventory") as inspect,
        ):
            packet = Path(temp) / "packet"
            packet.mkdir()
            (packet / "source.tex").symlink_to(Path(temp) / "outside")
            with self.assertRaisesRegex(ValueError, "self-contained"):
                rebuild(packet, Path(temp) / "reader")
            inspect.assert_not_called()

    def test_packet_rejects_nested_build_outputs(self):
        with tempfile.TemporaryDirectory() as temp:
            packet = Path(temp) / "packet"
            (packet / "sources").mkdir(parents=True)
            (packet / "sources/manuscript.pdf").touch()
            save(packet / "manifest.json", {"schemaVersion": 1, "files": inventory(packet)})
            with self.assertRaisesRegex(ValueError, "Build products"):
                rebuild(packet, Path(temp) / "reader")

    def test_tampered_packet_never_compiles(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("adapters.manuscript.subprocess.run") as run,
        ):
            packet = Path(temp) / "packet"
            packet.mkdir()
            source = packet / "draft.tex"
            source.write_text("before")
            save(packet / "manifest.json", {"schemaVersion": 1, "files": inventory(packet)})
            source.write_text("after")
            with self.assertRaisesRegex(ValueError, "changed or missing"):
                rebuild(packet, Path(temp) / "reader")
            run.assert_not_called()
