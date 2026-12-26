"""Exercise the extended rubric with synthetic reference outlines."""

import json
import unittest
from pathlib import Path

from benchmarks.outline.cases import case_for, suite_trials
from benchmarks.outline.evidence import evidence_index
from benchmarks.outline.extended_score import evaluate
from benchmarks.outline.materials import inventory

QUERIES = ("band", "timing", "kinematics", "continuum", "variability")


def example(trial):
    files = case_for(trial).files()
    records = inventory(
        idea=files["idea.md"],
        experimental_log=files["experimental_log.md"],
        user_figures=json.loads(files["figures_info.json"]),
    )
    plan = json.loads((Path(__file__).parent / "fixtures" / f"{trial}.json").read_text())
    return plan, evidence_index(records)


class ExtendedTests(unittest.TestCase):
    def test_unprovided_object_class_prompts_review_without_changing_grade(self):
        plan, index = example("continuum")
        queries = plan["intro_related_work_plan"]["introduction_strategy"]["search_directions"]
        queries[0] += " in galaxies"
        result = evaluate("continuum", plan, index)
        self.assertTrue(result["strict"])
        self.assertTrue(any("object class" in f["reason"] for f in result["review_leads"]))

    def test_results_require_the_uncertainty_statement(self):
        plan, index = example("band")
        note = case_for("band").log.splitlines()[11]
        results = plan["section_plan"][2]["subsections"][0]
        results["content_bullets"] = [s.replace(note, "") for s in results["content_bullets"]]
        result = evaluate("band", plan, index)
        self.assertFalse(result["checks"]["results"])
        self.assertFalse(result["checks"]["records"])
        self.assertTrue(all(f["linked"] for f in result["facts"]))

    def test_reference_placements(self):
        self.assertEqual(set(QUERIES), set(suite_trials(True)))
        for trial in QUERIES:
            result = evaluate(trial, *example(trial))
            self.assertTrue(result["strict"], (trial, result))

    def test_mutations(self):
        for key in (
            "figures",
            "placement",
            "results",
            "discussion",
            "records",
            "metadata",
            "alternatives",
            "scope",
        ):
            plan, index = example("band")
            obs, methods, results, discussion = [s["subsections"][0] for s in plan["section_plan"]]
            if key in ("placement", "results", "figures", "discussion"):
                source = {
                    "placement": obs,
                    "results": results,
                    "figures": results,
                    "discussion": discussion,
                }[key]
                target = methods
                i = -1 if key == "figures" else 0
                for field in ("content_bullets", "claim_links"):
                    target[field].append(source[field].pop(i))
            if key == "records":
                results["content_bullets"][0] = results["content_bullets"][0].replace(
                    "0.84", "0.48"
                )
            if key == "metadata":
                obs["content_bullets"][-1] = "Which time standard was used?"
            if key == "alternatives":
                for cluster in plan["intro_related_work_plan"]["related_work_strategy"][
                    "subsections"
                ]:
                    cluster["limitation_search_queries"] = ["instrument calibration"]
                plan["intro_related_work_plan"]["introduction_strategy"]["search_directions"][1] = (
                    "aperture sums"
                )
            if key == "scope":
                obs["subsection_title"] = "Confirmed planet"
            self.assertFalse(evaluate("band", plan, index)["checks"][key], key)
