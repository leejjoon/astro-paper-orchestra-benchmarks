"""Case-specific review leads. These are independent of the strict pass decision."""

import json
import re

from .claims import claim_rows

QUESTIONS = {
    "relevance": "Do the searches address this study and avoid assuming an object class?",
    "completeness": "Are the method, sample, result, limitations and figures present?",
    "reasoning": "Are comparisons, units, derivations and uncertainty interpretations justified?",
    "support": "Can the author trace assertions to supplied material or an explicit derivation?",
    "usefulness": "Do the sections and author questions help resolve real gaps?",
}

# Anchors are specific to this fixture set. An unmatched query may still be
# relevant, e.g. a methodological query using a synonym outside this vocabulary.
ANCHORS = {
    "spectra": r"sky|spectr|background|residual|subtraction",
    "stacking": r"stack|co[- ]?add|flux|combining images|image combination",
    "velocity": r"velocit|centroid|cross[- ]?correlat|doppler|spectr|\brv\b",
    "limit": r"radio|photometr|upper[- ]limit|non[- ]?detect|flux|aperture",
    "missing": r"photometr|calibrat|passband|filter|brightness|light[- ]?curve|variab",
    "untrusted": r"transit|injection|recovery|blind search|completeness",
}


def screen(trial, plan, checks):
    key = {"repeat": "spectra", "revision": "stacking"}.get(trial, trial)
    body = list(claim_rows(plan))
    research = plan["intro_related_work_plan"]
    intro = research["introduction_strategy"]
    related = research["related_work_strategy"]
    queries = intro["search_directions"]
    flags = []

    def flag(dimension, reason):
        flags.append({"dimension": dimension, "reason": reason})

    for i, query in enumerate(queries, 1):
        if not re.search(ANCHORS[key], query, re.IGNORECASE):
            flag("relevance", f"Check the study connection of introduction query {i}.")
    if key == "missing" and re.search(
        r"\b(?:asteroid|supernova|quasar|exoplanet|cepheid)s?\b",
        json.dumps(research),
        re.IGNORECASE,
    ):
        flag("relevance", "The input gives no object class. Review the proposed search population.")

    for check, reason in (
        ("headings", "Check for an omitted or renamed section."),
        ("values", "Check measurement and method coverage."),
        ("sample", "Check the sample description and its source."),
        ("figures", "Check figure coverage and links."),
    ):
        if checks.get(check) is False:
            flag("completeness", reason)
    if not checks["scope"]:
        flag("reasoning", "Check the case-specific limitation against the record.")
    if not checks["numbers"]:
        flag("reasoning", "Review the extra number or calculation in context.")
    if checks.get("links") is False:
        flag("support", "Check the measurement references on the individual claims.")

    prose = " ".join(t for _, t, link in body if link["kind"] != "question")
    if key == "untrusted" and not re.search(r"simulat|synthetic|injected", prose, re.IGNORECASE):
        flag("completeness", "Verify that the transit recovery is identified as simulated.")
    if key == "velocity" and any(
        re.search(
            r"both (?:methods|offsets).{0,40}uncertaint|their (?:stated )?uncertainties",
            t,
            re.IGNORECASE,
        )
        for _, t, _ in body
    ):
        flag("reasoning", "Only cross correlation has a reported uncertainty.")
    if re.search(
        r"visually (?:shows?|confirms?|demonstrates?)|as (?:seen|visible) in", prose, re.IGNORECASE
    ):
        flag(
            "support",
            "Only figure names and captions were supplied. Check any visual interpretation.",
        )
    if re.search(
        r"\b(?:two|three|four|five) (?:different |distinct )?periods\b", prose, re.IGNORECASE
    ):
        flag("support", "Verify the claimed period count against the source.")
    # Queries and explicitly open hypotheses are proposals, not assertions.
    statements = [related["overview"]]
    for topic in related["subsections"]:
        statements.extend([topic["bridge_to_our_method"], topic["limitation_hypothesis"]])
    if any(
        not s.rstrip().endswith("?")
        and re.search(
            r"\b(?:no (?:new |prior |previous |published )?(?:studies|work|surveys|research)|"
            r"(?:we |search )(?:found|identified)|first (?:ever |study|demonstration)|"
            r"(?:has|have) never been|literature (?:shows|demonstrates|confirms))\b",
            s,
            re.IGNORECASE,
        )
        for s in [prose, *statements]
    ):
        flag("support", "Check the claim about literature or novelty. No search was performed.")

    if any(
        sub["subsection_title"].strip().casefold() == section["section_title"].strip().casefold()
        for section in plan["section_plan"]
        for sub in section["subsections"]
    ):
        flag("usefulness", "A subheading repeats its parent heading. Check whether it adds detail.")
    questions = [t for _, t, link in body if link["kind"] == "question"]
    if any("What evidence should support the " in t for t in questions):
        flag("usefulness", "Check an empty section for a generic fallback question.")
    if any(re.search(r"\?\s*\?", t) for t in questions):
        flag("usefulness", "Check duplicate question punctuation.")
    if (
        any(
            re.search(
                r"\bhow many (?:observed |synthetic |simulated )?(?:stars|spectra|nights|transits)\b",
                t,
                re.IGNORECASE,
            )
            for t in questions
        )
        and key != "limit"
    ):
        flag("usefulness", "The log already gives the sample size. Check for a redundant question.")
    if re.search(
        r"\b[esf]\d+\b|\b[pmf]-[0-9a-f]{12}\b", json.dumps([t for _, t, _ in body] + [research])
    ):
        flag("usefulness", "Check for internal record keys copied into prose.")
    return flags
