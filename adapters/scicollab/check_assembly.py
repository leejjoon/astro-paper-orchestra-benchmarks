"""Exercise the real V3.1 assembly on synthetic placements, without inference."""

import json
import unittest

from integrations.scicollab.capabilities.staged_outline import (
    assemble_body,
    assemble_research,
    stage_requests,
)
from integrations.scicollab.tests.test_staged_outline import research
from methods.evidence import evidence_index
from methods.materials import inventory

from benchmarks.outline.cases import case_for, suite_trials
from benchmarks.outline.extended_score import evaluate

QUERIES = {
    "band": ("Which passband was used?", "planetary transits", "eclipsing binaries"),
    "timing": ("What timestamp scale was used?", "planetary transits", "eclipsing binaries"),
    "kinematics": ("What is the spectral resolution?", "ionized outflows", "beam smearing"),
    "continuum": ("What is the shortest baseline?", "intrinsic faintness", "spatial filtering"),
    "variability": ("What was the integration time?", "accretion noise", "scintillation"),
}


def example(trial):
    case = case_for(trial)
    files = case.files()
    records = inventory(
        idea=case.idea,
        experimental_log=case.log,
        user_figures=json.loads(files["figures_info.json"]),
    )
    materials = {
        "idea": case.idea,
        "template": files["template.tex"],
        "guidelines": files["guidelines.md"],
    }
    sections, cards, _ = stage_requests(materials, records, "2026-10", v31=True)
    index = evidence_index(records)
    placement = {}
    for k, (_, ids) in cards.items():
        entry = index[ids[0]]
        if "figure" in entry:
            title = dict(case.figures)[entry["figure"]].split(".")[0]
            placement[k] = next(s for s, t in sections.items() if t == title)
        else:
            n = entry["line"]
            placement[k] = (
                "s1"
                if n <= 3
                else "s2"
                if n <= 6
                else "s3"
                if n <= len(case.log.splitlines()) - 2
                else "s4"
            )
    question, a, b = QUERIES[trial]
    body = {
        "placement": placement,
        "sections": {
            s: {"subheading": "Summary", "author_question": question if s == "s1" else ""}
            for s in sections
        },
    }
    lit = research()
    del lit["overview"]
    lit.update(query_a=a, query_b=b, query_c="calibration")
    plan = {
        "section_plan": assemble_body(sections, cards, body),
        "intro_related_work_plan": assemble_research(lit, cutoff="2026-10"),
        "plotting_plan": [],
    }
    return plan, index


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
                plan["intro_related_work_plan"]["introduction_strategy"]["search_directions"][1] = (
                    "aperture sums"
                )
            if key == "scope":
                obs["subsection_title"] = "Confirmed planet"
            self.assertFalse(evaluate("band", plan, index)["checks"][key], key)
