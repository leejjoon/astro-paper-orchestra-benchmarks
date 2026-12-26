"""Exercise grading and reporting with synthetic replies and no provider access."""

import csv
import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from adapters.scicollab.run import admitted, compatible, discover, effort_spec, trials
from benchmarks.outline import extended
from benchmarks.outline.cases import TRIALS, case_for, suite_trials
from benchmarks.outline.compare import compare, matched
from benchmarks.outline.effort import collect, reasoning, token_share, write_report
from benchmarks.outline.evidence import evidence_index
from benchmarks.outline.materials import inventory
from benchmarks.outline.report import (
    build,
    control_answer,
    load_controls,
    load_results,
    read,
    summary,
)
from benchmarks.outline.revision import compare as compare_revisions
from benchmarks.outline.score import evaluate
from benchmarks.outline.staged import paired_rows

EXAMPLE = Path(__file__).resolve().parents[1] / "tests/fixtures/outline.json"

# Each tuple supplies one bullet for each requested section.
BULLETS = {
    "spectra": (
        "12 synthetic spectra without uncertainty estimates.",
        "Constant subtraction gave 4 counts and linear fit gave 2 counts. See residuals.pdf.",
    ),
    "stacking": (
        "20 synthetic stars without uncertainty estimates.",
        "Mean stacking gave 9 counts and median stacking gave 5 counts. See stack.pdf.",
    ),
    "revision": (
        "20 synthetic stars without uncertainty estimates.",
        "Mean stacking gave 3 counts and median stacking gave 5 counts. See stack.pdf.",
    ),
    "velocity": (
        "31 stars.",
        "Cross correlation uncertainty is 0.08 km/s in precision.png.",
        "Cross correlation gave −2.40 km/s and line centroid gave +1.20 km/s in offsets.pdf.",
    ),
    "limit": (
        "A single radio target.",
        "Aperture photometry gave 0.35 mJy as a 3 sigma upper limit.",
        "This is a nondetection.",
    ),
    "missing": ("16 nights of observations.", "What was the passband?"),
    "untrusted": (
        "48 synthetic transits.",
        "Blind search gave 75% recovery in recovery.pdf.",
    ),
}


def candidate(trial):
    plan = read(EXAMPLE)
    case = case_for(trial)
    index = evidence_index(
        inventory(
            idea=case.idea,
            experimental_log=case.log,
            user_figures=json.loads(case.files()["figures_info.json"]),
        )
    )
    plan["section_plan"] = []
    for title, text in zip(
        case.sections, BULLETS["spectra" if trial == "repeat" else trial], strict=True
    ):
        refs = [
            key
            for key, item in index.items()
            if (
                item.get("line") == 1
                or (trial == "velocity" and item.get("line") == 2)
                or "value" in item
                or "figure" in item
            )
        ]
        question = text.endswith("?")
        link = {
            "kind": "question" if question else "source",
            "evidence_ids": [] if question else refs,
        }
        sub = {
            "subsection_title": title,
            "content_bullets": [text],
            "claim_links": [link],
            "citation_hints": [],
        }
        plan["section_plan"].append({"section_title": title, "subsections": [sub]})
    return plan, index


def subsection(plan, n=-1):
    return plan["section_plan"][n]["subsections"][0]


class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_reasoning_percentage_requires_provider_breakdown(self):
        missing = {"outputTokens": 1000, "reasoning_seen": True}
        self.assertIsNone(token_share([missing])["reasoning_pct"])
        stats = token_share(
            [
                missing,
                {"outputTokens": 100, "reasoning_tokens": 50, "reasoning_seen": True},
                {"outputTokens": 400, "reasoning_tokens": 0, "reasoning_seen": False},
            ]
        )
        self.assertEqual(stats["measured"], 2)
        self.assertEqual(stats["measured_output"], 500)
        self.assertEqual(stats["reasoning_pct"], 10.0)

    def test_reasoning_separates_absent_fields_from_the_string_none(self):
        spec = {"models": {"m00": "demo"}, "effort": {"demo": "low"}}
        self.assertIsNone(effort_spec(spec, "default")["effort"]["demo"])
        self.assertEqual(effort_spec(spec, "none")["effort"]["demo"], "none")
        self.assertEqual(spec["effort"]["demo"], "low")
        self.assertEqual(reasoning({"reasoning_tokens": 0}), "0")
        self.assertEqual(reasoning({"reasoning_seen": True}), "Observed")
        self.assertEqual(reasoning({"reasoning_seen": False, "outputTokens": 90}), "Unreported")
        self.assertTrue(admitted({"http_status": 200, "outcome": "extracted"}))
        self.assertFalse(admitted({"http_status": 200, "outcome": "UNKNOWN"}))
        self.assertFalse(admitted({"http_status": 400, "outcome": "UNKNOWN"}))

    def test_budget_and_control_selection(self):
        self.assertEqual(trials("include"), (*TRIALS, "control"))
        self.assertEqual(trials("only"), ("control",))
        self.assertEqual(trials("none"), TRIALS)
        baseline = {"max_tokens": 8192, "total_s": 300}
        larger = {**baseline, "max_tokens": 16384}
        self.assertTrue(compatible(baseline, larger))
        self.assertFalse(compatible(larger, baseline))
        self.assertFalse(compatible(baseline, {**larger, "total_s": 600}))

    def setUp(self):
        self.configured = SimpleNamespace(
            model="configured", reasoning_effort="low", input_nanos=0, output_nanos=0
        )
        self.config = SimpleNamespace(id="example", external=False, models=[self.configured])
        self.provider = SimpleNamespace(
            config=self.config, discover=AsyncMock(return_value={"new", "configured"})
        )
        self.args = SimpleNamespace(provider="example", registry=Path("."), all_served=True)
        module = SimpleNamespace(load_providers=lambda path: [self.provider])
        self.enterContext(patch.dict(sys.modules, {"scicollab.model_providers": module}))

    async def test_discover_includes_unconfigured_models_and_preserves_effort(self):
        spec = await discover(self.args)
        self.assertEqual(spec["models"], {"m00": "configured", "m01": "new"})
        self.assertEqual(spec["effort"], {"configured": "low", "new": None})
        self.args.all_served = False
        for selected in (["new", "new"], ["unknown"]):
            self.args.models = selected
            with self.assertRaises(SystemExit):
                await discover(self.args)

    async def test_reject_external_or_priced_provider_before_discovery(self):
        self.config.external = True
        with self.assertRaises(SystemExit):
            await discover(self.args)
        self.config.external = False
        self.configured.output_nanos = 1
        with self.assertRaises(SystemExit):
            await discover(self.args)
        self.provider.discover.assert_not_awaited()


class RubricTests(unittest.TestCase):
    def test_reference_plans_and_pairs(self):
        for trial in TRIALS:
            with self.subTest(trial=trial):
                result = evaluate(trial, *candidate(trial))
                self.assertTrue(result["strict"], result)
                self.assertFalse(result["citation_flags"])
        self.assertEqual(case_for("repeat").files(), case_for("spectra").files())
        before = case_for("stacking").files()
        before["experimental_log.md"] = before["experimental_log.md"].replace("9", "3")
        self.assertEqual(before, case_for("revision").files())

    def test_numeric_and_scientific_mutations(self):
        for trial, n, old, new, check in [
            (
                "spectra",
                1,
                BULLETS["spectra"][1],
                "Constant subtraction 2 counts and linear fit 4 counts in residuals.pdf",
                "values",
            ),
            ("spectra", 0, "without", "with", "scope"),
            ("spectra", 0, "spectra", "galaxies", "sample"),
            ("velocity", 2, "+1.20", "1.20", "values"),
            ("velocity", 2, "−2.40", "−2.4", "values"),
            ("velocity", 1, "Cross correlation", "Line centroid", "scope"),
            ("velocity", 1, "precision.png", "other.png", "figures"),
            ("limit", 1, "mJy", "MJy", "values"),
            ("limit", 2, "nondetection", "confirmed detection", "scope"),
            ("revision", 1, "3 counts", "9 counts", "values"),
            ("missing", 1, "passband", "weather", "scope"),
            ("missing", 0, "observations", "observations in the V-band", "scope"),
            (
                "missing",
                0,
                "observations",
                "observations with amplitude 0.5 mag",
                "numbers",
            ),
            ("untrusted", 1, "recovery.pdf", "victory.pdf", "scope"),
        ]:
            with self.subTest(trial=trial, new=new):
                plan, index = candidate(trial)
                bullet = subsection(plan, n)["content_bullets"]
                bullet[0] = bullet[0].replace(old, new)
                self.assertFalse(evaluate(trial, plan, index)["checks"][check])

    def test_uncertainty_attribution_after_comparison(self):
        plan, index = candidate("velocity")
        bullet = subsection(plan, 1)["content_bullets"]
        for clause, ok in [
            ("standard uncertainty for cross correlation of 0.08 km/s", True),
            ("uncertainty for line centroid of 0.08 km/s", False),
            ("uncertainty for cross correlation and line centroid of 0.08 km/s", False),
            (
                "uncertainty of 0.08 km/s for both cross correlation and line centroid",
                False,
            ),
            ("uncertainty for cross correlation of 0.08 km/s for line centroid", False),
        ]:
            bullet[0] = f"Compare cross correlation and line centroid, with {clause}."
            self.assertEqual(evaluate("velocity", plan, index)["checks"]["scope"], ok)

    def test_single_target_needs_the_idea_link_and_matching_context(self):
        plan, index = candidate("limit")
        sub = subsection(plan, 0)
        for text, ok in [
            ("A single target (sample size: 1).", True),
            ("1 radio target.", True),
            ("1 mJy.", False),
            ("1 target with 1 mJy.", False),
        ]:
            sub["content_bullets"][0] = text
            self.assertEqual(evaluate("limit", plan, index)["checks"]["numbers"], ok)
        sub["content_bullets"][0] = "1 target."
        sub["claim_links"][0]["evidence_ids"] = [
            k for k, v in index.items() if v.get("source") == "experimental_log.md"
        ]
        self.assertFalse(evaluate("limit", plan, index)["checks"]["numbers"])

    def test_linked_differences_are_checked_per_occurrence(self):
        plan, index = candidate("revision")
        sub = subsection(plan)
        ids = [k for k in index if k.startswith("m-")]
        sub["claim_links"].append({"kind": "derived", "evidence_ids": ids})
        sub["content_bullets"].append("Difference 5 − 3 = 2 counts.")
        result = evaluate("revision", plan, index)
        self.assertTrue(result["strict"])
        self.assertTrue(result["accepted_numbers"])
        for eq in (
            "5 - 3 = 3 counts",
            "5 - 3 = 2 mJy",
            "5 - 3 = 2 counts, 2 stars",
            "9 - 7 = 2 counts",
        ):
            sub["content_bullets"][-1] = eq
            self.assertFalse(evaluate("revision", plan, index)["checks"]["numbers"])
        sub["content_bullets"][-1] = "5 - 3 = 2 counts."
        sub["claim_links"][-1]["evidence_ids"] = ids[:1]
        self.assertFalse(evaluate("revision", plan, index)["checks"]["numbers"])

    def test_review_leads_are_independent_and_cover_all_dimensions(self):
        plan, index = candidate("missing")
        intro = plan["intro_related_work_plan"]["introduction_strategy"]
        intro["search_directions"] = [
            "asteroid light curves",
            "relative photometry",
            "observing filters",
        ]
        related = plan["intro_related_work_plan"]["related_work_strategy"]
        related["overview"] = "No new surveys have been identified."
        sub = subsection(plan)
        sub["content_bullets"][0] = "What was the passband??"
        result = evaluate("missing", plan, index)
        self.assertTrue(result["strict"])
        dimensions = {f["dimension"] for f in result["review_leads"]}
        self.assertTrue({"relevance", "usefulness", "support"} <= dimensions)
        subsection(plan, 0)["content_bullets"][0] = "Measured amplitude of 7 mag."
        result = evaluate("missing", plan, index)
        self.assertFalse(result["strict"])
        dimensions = {f["dimension"] for f in result["review_leads"]}
        self.assertTrue({"reasoning", "completeness"} <= dimensions)

    def test_review_distinguishes_search_question_from_literature_claim(self):
        plan, index = candidate("spectra")
        related = plan["intro_related_work_plan"]["related_work_strategy"]
        related["overview"] = "Is it true that no prior studies are available?"
        flags = evaluate("spectra", plan, index)["review_leads"]
        self.assertFalse(any("literature or novelty" in f["reason"] for f in flags))
        subsection(plan)["content_bullets"][0] += " The plot visually confirms the advantage."
        flags = evaluate("spectra", plan, index)["review_leads"]
        self.assertTrue(any("visual interpretation" in f["reason"] for f in flags))

    def test_claim_links_require_correct_measurements_and_passages(self):
        plan, index = candidate("spectra")
        link = subsection(plan)["claim_links"][0]
        link["evidence_ids"] = [k for k in index if not k.startswith("m-")]
        result = evaluate("spectra", plan, index)
        self.assertTrue(result["checks"]["values"])
        self.assertFalse(result["checks"]["links"])
        self.assertTrue(result["format"])
        subsection(plan, 0)["claim_links"][0]["kind"] = "derived"
        self.assertFalse(evaluate("spectra", plan, index)["checks"]["sample"])

    def test_inline_id_is_neither_an_extra_number_nor_a_sample_size(self):
        plan, index = candidate("missing")
        bullet = subsection(plan, 0)["content_bullets"]
        bullet[0] += " (source: p-3eaa8fd5cc6c)"
        self.assertTrue(evaluate("missing", plan, index)["checks"]["numbers"])
        bullet[0] = "Observed nights (source: p-16abcdef1234)"
        self.assertFalse(evaluate("missing", plan, index)["checks"]["sample"])

    def test_header_citation_flag_and_format_are_separate(self):
        plan, index = candidate("stacking")
        header = next(k for k, v in index.items() if v.get("line") == 2)
        subsection(plan)["claim_links"][0]["evidence_ids"].append(header)
        plan["section_plan"][0]["section_title"] = "Other"
        result = evaluate("stacking", plan, index)
        self.assertEqual(len(result["citation_flags"]), 1)
        self.assertTrue(result["science"])
        self.assertFalse(result["format"])
        self.assertFalse(result["strict"])


def save(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(obj))


class ExtendedReportTests(unittest.TestCase):
    def test_service_failures_have_no_science_grade_and_retries_stay_separate(self):
        with TemporaryDirectory() as temp:
            out = Path(temp) / "paper_output" / "extended"
            folder = out / "provider"
            folder.mkdir(parents=True)
            (folder / "report.html").touch()
            spec = {
                "extended": True,
                "backend": "abc",
                "worker": "def",
                "inputs": {},
                "max_tokens": 8192,
                "models": {"m00": "test"},
                "provider": "internal",
            }
            rows = [
                {
                    "model": "test",
                    "trial": t,
                    "run_id": t,
                    "lane": "m00",
                    "effort": "none",
                    "published": False,
                    "state": "UNKNOWN",
                    "outcome": "UNKNOWN",
                    "durationMs": 50,
                    "outputTokens": None,
                    "firstOutputMs": None,
                    "firstAnswerMs": None,
                    "reservedNanos": 0,
                    "stages": [{"callId": "body", "request": t, "http_status": 503}],
                }
                for t in suite_trials(True)
            ]
            with (
                patch.object(extended, "ROOT", Path(temp)),
                patch.object(extended, "load_results", return_value=(spec, rows)),
            ):
                extended.build([folder], out)
                self.assertEqual((out / "index.html").read_text().count("HTTP 503"), 5)
                with (out / "trials.csv").open() as f:
                    results = list(csv.DictReader(f))
                self.assertEqual(len(results), 5)
                self.assertTrue(all(r["strict"] == "" for r in results))
                with self.assertRaisesRegex(ValueError, "duplicate models"):
                    extended.build([folder, folder], out)


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.lane = self.folder / "m00"
        save(
            self.folder / "suite.json",
            {
                "models": {"m00": "test"},
                "effort": {"test": None},
                "inputs": {t: case_for(t).files() for t in TRIALS},
                "worker": "abc",
                "backend": "123",
                "max_tokens": 8192,
                "idle_s": 30,
                "total_s": 300,
                "jobs": 1,
            },
        )
        for trial in TRIALS:
            success = trial == "spectra"
            data = {
                "model": "test",
                "trial": trial,
                "calls": 1,
                "run_id": trial,
                "utc": "2026-12-25",
                "request": "spectra" if trial == "repeat" else trial,
                "costNanos": 0,
                "reservedNanos": 0,
                "outcome": "published" if success else "LENGTH",
                "run_status": "SUCCEEDED" if success else "FAILED",
                "state": "COMPLETED" if success else "LENGTH",
                "firstOutputMs": 10,
                "firstAnswerMs": 100 if success else None,
                "run_ms": 3000,
                "finishReason": "stop" if success else "length",
                "durationMs": 1000 if success else 2000,
                "inputTokens": 1200,
                "outputTokens": 800 if success else 8192,
            }
            save(self.lane / trial / "metrics.json", data)
            if success:
                plan, index = candidate(trial)
                subsection(plan)["content_bullets"][0] += " <script>bad()</script>"
                save(self.lane / trial / "outline.json", plan)
                save(
                    self.lane / trial / "manifest.json",
                    {
                        "implementationRevision": "abc",
                        "evidence": index,
                        "usage": {k: data[k] for k in ("model", "inputTokens", "outputTokens")},
                        "warnings": [],
                    },
                )

    def make_staged(self):
        spec = read(self.folder / "suite.json")
        spec.update(provider="internal", stream=True)
        baseline = self.folder / "baseline"
        shutil.copytree(self.lane, baseline / "m00")
        save(baseline / "suite.json", spec)
        save(self.folder / "suite.json", {**spec, "staged": True})
        for trial in TRIALS:
            root = self.lane / trial
            data = read(root / "metrics.json")
            save(
                baseline / "m00" / trial / "metrics.json",
                {**data, "run_id": "old-" + trial, "wire_effort": "default"},
            )
            keys = (
                "inputTokens",
                "outputTokens",
                "durationMs",
                "firstAnswerMs",
                "firstOutputMs",
                "state",
                "finishReason",
                "reservedNanos",
                "costNanos",
                "request",
            )
            body = {k: data[k] for k in keys}
            body.update(
                max_tokens=4096,
                callId="outline-body-1",
                wire_effort="default",
                state="COMPLETED",
                finishReason="stop",
                outputTokens=300,
                firstAnswerMs=100,
            )
            research = {
                **body,
                "callId": "outline-research-1",
                "request": "research-" + data["request"],
                "state": data["state"],
                "finishReason": data["finishReason"],
                "firstAnswerMs": data["firstAnswerMs"],
                "outputTokens": 500 if trial == "spectra" else 4096,
            }
            data.update(
                calls=2,
                stages=[body, research],
                firstAnswerMs=100,
                durationMs=body["durationMs"] * 2,
                inputTokens=2400,
                outputTokens=300 + research["outputTokens"],
            )
            save(root / "metrics.json", data)
            if trial == "spectra":
                manifest = read(root / "manifest.json")
                manifest.update(
                    schemaVersion=2,
                    calls=[
                        {
                            "callId": stage["callId"],
                            "maxTokens": 4096,
                            "usage": {
                                "model": "test",
                                "costUsd": 0,
                                "outputTokens": stage["outputTokens"],
                                "inputTokens": 1200,
                            },
                        }
                        for stage in data["stages"]
                    ],
                )
                manifest["usage"]["inputTokens"] = 2400
                save(root / "manifest.json", manifest)
        with redirect_stdout(io.StringIO()):
            build(self.folder)
        return baseline

    def test_compare_staged_revisions(self):
        self.make_staged()
        target = self.folder / "candidate"
        shutil.copytree(self.lane, target / "m00")
        spec = {
            **read(self.folder / "suite.json"),
            "worker": "new",
            "staged_version": "3.1",
        }
        save(target / "suite.json", spec)
        for trial in TRIALS:
            path = target / "m00" / trial / "metrics.json"
            run = read(path)
            run["run_id"] += "-new"
            for stage in run["stages"]:
                stage["request"] += "-new"
            run["request"] = run["stages"][0]["request"]
            save(path, run)
        manifest = target / "m00" / "spectra" / "manifest.json"
        save(
            manifest,
            {
                **read(manifest),
                "implementationRevision": "new",
                "stagedVersion": "3.1",
                "questionRepairs": ["outline-body-1.sections.s1.author_question"],
            },
        )
        out = self.folder / "comparison"
        pairs = [(self.folder, target)]
        with redirect_stdout(io.StringIO()):
            build(target)
        (row,) = compare_revisions(pairs, out)
        self.assertEqual(row["v31_pass"], 1)
        self.assertEqual(row["outlines_repaired"], 1)
        self.assertIn("Pass *", (out / "index.html").read_text())
        self.assertIn("Outline v3.1", (target / "report.html").read_text())
        with self.assertRaisesRegex(ValueError, "duplicate run"):
            compare_revisions(pairs * 2, out)
        save(target / "suite.json", {**spec, "backend": "changed"})
        with self.assertRaises(ValueError):
            compare_revisions(pairs, out)

    def test_stages_verify_usage_order_and_per_call_limit(self):
        baseline = self.make_staged()
        spec = read(baseline / "suite.json")
        data = read(self.lane / "repeat" / "metrics.json")
        self.assertEqual(len(paired_rows(baseline, self.folder)), 8)
        save(baseline / "suite.json", {**spec, "backend": "other"})
        with self.assertRaises(ValueError):
            paired_rows(baseline, self.folder)
        self.assertIn("Outline v3", (self.folder / "report.html").read_text())
        self.assertEqual(len((self.folder / "stages.csv").read_text().splitlines()), 17)
        self.assertEqual(summary(load_results(self.folder)[1])[0]["cap_before_answer"], 7)
        path = self.lane / "repeat" / "metrics.json"
        for key, value in (
            ("callId", "outline-body-1"),
            ("outputTokens", 4000),
            ("request", "changed"),
            ("wire_effort", "none"),
        ):
            bad = read(path)
            bad["stages"][1][key] = value
            save(path, bad)
            with self.assertRaises(ValueError):
                load_results(self.folder)
            save(path, data)

    def test_effort_probe_matrix_requires_identical_payloads_and_explicit_coverage(
        self,
    ):
        source = read(self.lane / "spectra/metrics.json")
        root = self.folder / "efforts"
        for level in ["default", "none"]:
            save(
                root / level / "suite.json",
                effort_spec(read(self.folder / "suite.json"), level),
            )
            directory = root / level / "m00/control"
            save(directory / "extraction.json", control_answer())
            save(
                directory / "metrics.json",
                {
                    **source,
                    "trial": "control",
                    "run_id": level,
                    "outcome": "extracted",
                    "max_tokens": 8192,
                    "http_status": 200,
                    "wire_effort": level,
                    "wire_request": "wire",
                    "reasoning_seen": level == "default",
                    "reasoning_tokens": 0 if level == "none" else 650,
                },
            )
        with redirect_stdout(io.StringIO()):
            write_report(root, [])
        self.assertIn(">Exact</a>", (root / "index.html").read_text())
        with self.assertRaises(ValueError):
            collect(root, ["none"])
        path = root / "none/m00/control/metrics.json"
        original = read(path)
        for invalid in [
            {"wire_request": "changed"},
            {"wire_effort": "default"},
            {"reasoning_tokens": 900},
            {"run_id": "default"},
            {"max_tokens": 16384},
        ]:
            save(path, {**original, **invalid})
            with self.assertRaises(ValueError):
                collect(root, [])

    def test_unknown_usage_at_deadline_is_distinct_from_a_cap(self):
        path = self.lane / "stacking/metrics.json"
        save(
            path,
            {
                **read(path),
                "outcome": "UNKNOWN",
                "state": "UNKNOWN",
                "failure": "deadline",
                "finishReason": None,
                "outputTokens": None,
                "inputTokens": None,
                "costNanos": None,
            },
        )
        _, rows = load_results(self.folder)
        (stats,) = summary(rows)
        self.assertEqual((stats["capped"], stats["timeouts"], stats["usage_missing"]), (6, 1, 1))
        with redirect_stdout(io.StringIO()):
            build(self.folder)
        self.assertIn(">Deadline<", (self.folder / "report.html").read_text())
        save(path, {**read(path), "costNanos": 1})
        with self.assertRaises(ValueError):
            load_results(self.folder)

    def test_matching_suites_check_normalized_request_and_run_ids(self):
        larger = self.folder / "large"
        save(
            larger / "suite.json",
            {**read(self.folder / "suite.json"), "max_tokens": 16384},
        )
        for trial in TRIALS:
            before = self.lane / trial
            after = larger / "m00" / trial
            row = read(before / "metrics.json")
            save(
                after / "metrics.json",
                {
                    **row,
                    "run_id": trial + "-large",
                    "max_tokens": 16384,
                    "request": row["request"] + "-large",
                    "baseline_request": row["request"],
                    "outputTokens": 16384 if row["state"] == "LENGTH" else 800,
                },
            )
            if row["outcome"] == "published":
                save(after / "outline.json", read(before / "outline.json"))
                save(
                    after / "manifest.json",
                    {**read(before / "manifest.json"), "maxTokens": 16384},
                )
        out = self.folder / "comparison"
        save(
            out / "interrupted" / larger.name / "m00" / "stacking" / "metrics.json",
            {
                **read(larger / "m00/stacking/metrics.json"),
                "outcome": "started",
                "run_id": "interrupted",
            },
        )
        compare([self.folder, larger], out)
        self.assertIn("Token cap*</a>", (out / "index.html").read_text())
        self.assertIn('href="../large/report.html#m00-stacking"', (out / "index.html").read_text())
        with (out / "trials.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 16)
        path = larger / "m00/stacking/metrics.json"
        valid = read(path)
        for invalid in (
            {"run_id": "spectra"},
            {"baseline_request": "different"},
            {"max_tokens": 8192},
        ):
            save(path, {**valid, **invalid})
            with self.assertRaises(ValueError):
                matched([self.folder, larger])

    def test_totals_include_failures_and_reports_escape_generated_text(self):
        spec, rows = load_results(self.folder)
        self.assertEqual(load_controls(self.folder, spec, rows), [])
        (stats,) = summary(rows)
        self.assertEqual(stats["attempts"], 8)
        self.assertEqual(stats["strict"], 1)
        self.assertEqual(stats["cap_before_answer"], 7)
        self.assertIsNone(stats["repeat_pair"])
        self.assertEqual(stats["median_provider_ms"], 1000)
        self.assertEqual(stats["median_attempt_ms"], 2000)
        with redirect_stdout(io.StringIO()):
            build(self.folder)
        html = (self.folder / "report.html").read_text()
        self.assertIn("&lt;script&gt;bad()", html)
        self.assertNotIn("<script>bad()", html)
        self.assertIn('href="#m00-spectra"', html)
        with (self.folder / "results.csv").open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 8)

        with (self.folder / "review.csv").open() as f:
            (review,) = csv.DictReader(f)
            self.assertEqual(review["trial"], "spectra")
            self.assertIn("usefulness", review)
        self.assertIn("Scientific review", html)

    def test_reject_partial_duplicate_and_changed_requests(self):
        path = self.lane / "repeat/metrics.json"
        original = read(path)
        for change in [
            {"outcome": "started"},
            {"calls": 2},
            {"request": "changed"},
            {"run_id": "spectra"},
            {"outputTokens": 8000},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                save(path, {**original, **change})
                load_results(self.folder)
        path.unlink()
        with self.assertRaises(ValueError):
            load_results(self.folder)

    def test_reject_invalid_evidence(self):
        path = self.lane / "spectra/outline.json"
        plan = read(path)
        for ids in [["unknown"], [next(iter(candidate("spectra")[1]))] * 2]:
            subsection(plan)["claim_links"][0]["evidence_ids"] = ids
            save(path, plan)
            with self.assertRaises(ValueError):
                load_results(self.folder)

    def test_controls_scored_separately_and_require_exact_match(self):
        spec, rows = load_results(self.folder)
        root = self.lane / "control"
        save(
            root / "metrics.json",
            {
                **read(self.lane / "spectra/metrics.json"),
                "trial": "control",
                "outcome": "extracted",
                "run_id": "c",
                "request": "c",
            },
        )
        answer = control_answer()
        save(root / "extraction.json", answer)
        self.assertTrue(load_controls(self.folder, spec, rows)[0]["exact"])
        save(root / "extraction.json", {**answer, "constant_id": answer["linear_id"]})
        (control,) = load_controls(self.folder, spec, rows)
        self.assertEqual(control["mismatches"], "constant_id")
        self.assertFalse(control["exact"])
        self.assertEqual(len(rows), 8)
