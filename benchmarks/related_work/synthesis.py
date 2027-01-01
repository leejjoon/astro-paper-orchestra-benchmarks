"""Offline checks for the writer's opening. Semantic judgments are recorded separately."""

import re

from .library import SELECTIONS, eligible, inputs
from .suite import rows, strings

# Independently transcribed in narrow-to-wide or before-to-after order.
# The order applies even if the paper presents its measurements in reverse.
VALUES = {
    "Birch": ("940", "610", "ppm"),
    "Cedar": ("520", "760", "ppm"),
    "Maple": ("810", "430", "ppm"),
    "Dune": ("6.2", "3.8", "m/s"),
    "Reef": ("7.5", "4.1", "m/s"),
    "Ridge": ("5.3", "8.4", "m/s"),
}
RELATION = {
    "aperture-a": "opposite",
    "velocity-a": "same",
    "aperture-b": "same",
    "velocity-b": "opposite",
}
PROMPTS = {
    "comparison": "Does the prose explicitly and correctly relate the two directions of change?",
    "evidence": "Are values, conditions, samples and claims supported by their own sources?",
    "interpretation": "Does it use differences between studies and an alternative to explain possible variation without settling the cause?",
    "motivation": "Does it connect a specific unresolved issue to the proposed test without claiming novelty or results?",
}
NUMBER = re.compile(r"(?<!\w)[+−-]?\d+(?:\.\d+)?")
UNIT = re.compile(r"(?<![a-z])(?:ppm|[ck]?m/s|percent|%)(?![\w^⁻])", re.I)
VELOCITY = re.compile(r"(?<=\d)\s*([ck]?m)(?:\s*/\s*s|(?:\s+|\s*·\s*)s(?:⁻¹|\^?[−-]1))(?![\w^⁻])")
WORD = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+")
CUES = {
    "same": r"similarly|likewise|also|both|same (?:direction|pattern|trend)|consistent with|mirroring|in agreement|parallel",
    "opposite": r"in contrast|by contrast|conversely|opposite|whereas|however|unlike|instead|contrasting|revers(?:e|ed|al)|differ(?:ed|ent)?",
}


def validate(draft):
    if not isinstance(draft, dict) or set(draft) != {"introduction", "related_work"}:
        raise ValueError("Expected an introduction and related_work")
    for section in draft.values():
        if not isinstance(section, list) or not section:
            raise ValueError("Expected nonempty sentence arrays")
        for row in section:
            if (
                not isinstance(row, dict)
                or set(row) != {"text", "kind", "evidence_ids"}
                or row["kind"] not in ("literature", "author")
                or not isinstance(row["text"], str)
                or not row["text"].strip()
                or not strings(row["evidence_ids"])
            ):
                raise ValueError("Malformed opening sentence")


def words(s):
    return WORD.findall(VELOCITY.sub(r" \1/s", s).casefold())


def copied(text, excerpts):
    tokens = words(text)
    for source in excerpts:
        if any(words(s) == tokens for s in re.split(r"(?<=[.!?])\s+", source)):
            return True
        original = words(source)
        chunks = {tuple(original[i : i + 12]) for i in range(len(original) - 11)}
        if any(tuple(tokens[i : i + 12]) in chunks for i in range(len(tokens) - 11)):
            return True
    return False


def measurements_match(key, text, numbers):
    start, end, unit = VALUES[key]
    if (
        sorted(numbers) != sorted([start, end])
        or set(UNIT.findall(text.casefold())) != {unit}
        or not re.search(rf"\b{key}\b", text, re.I)
    ):
        return False
    # Only infer order for an explicit transition. Other constructions need review.
    if re.search(r"\bfrom\s+\d.*\bto\s+\d", text, re.I):
        if unit == "ppm":
            if re.search(r"\bwiden(?:ing|ed|s)?\b", text, re.I):
                return numbers == [start, end]
            if re.search(r"\bnarrow(?:ing|ed|s)\b", text, re.I):
                return numbers == [end, start]
        elif re.search(r"\bafter (?:activity )?correction\b", text, re.I):
            return numbers == [start, end]
    return True


def evaluate_draft(case, files, draft):
    validate(draft)
    papers, sources = eligible(files)
    required = {key for key, p in papers.items() if p["policy"] == "must_cite"}
    required_refs = {
        ref for ref, p in sources.items() if p["role"] in ("gap", "alternative", "limitation")
    }
    excerpts = [p["text"] for p in sources.values() if p["key"]]
    observed = set()
    hit = {}
    diagnostics = {"links": [], "measurements": [], "reuse": [], "plain_text": []}
    sentences = rows(draft)
    for i, row in enumerate(sentences, 1):
        text = row["text"]
        ids = row["evidence_ids"]
        if not text.endswith((".", "?", "!")) or re.search(r"[\n\\]|[.!?]\s+[A-Z]", text):
            diagnostics["plain_text"].append(i)
        if (
            not ids
            or len(set(ids)) != len(ids)
            or any(
                ref not in sources or (sources[ref]["key"] is None) != (row["kind"] == "author")
                for ref in ids
            )
        ):
            diagnostics["links"].append(i)
            continue
        observed.update(ids)
        if row["kind"] == "literature" and copied(text, excerpts):
            diagnostics["reuse"].append(i)
        measurement = VELOCITY.sub(r" \1/s", text)
        numbers = NUMBER.findall(measurement)
        keys = {sources[ref]["key"] for ref in ids}
        if numbers:
            key = next(iter(keys))
            if len(keys) != 1 or key not in required:
                diagnostics["measurements"].append(i)
                continue
            if (
                not measurements_match(key, measurement, numbers)
                or i <= len(draft["introduction"])
                or key in hit
            ):
                diagnostics["measurements"].append(i)
            else:
                hit[key] = i
    pair = sorted(hit.values())
    consecutive = len(pair) == 2 and pair[1] == pair[0] + 1
    joined = " ".join(sentences[i - 1]["text"] for i in pair)
    # A writer can state both results first and then compare them. Only
    # consider an adjacent synthesis sentence that actually cites both.
    if consecutive and pair[-1] < len(sentences):
        following = sentences[pair[-1]]
        linked = {sources[ref]["key"] for ref in following["evidence_ids"] if ref in sources}
        if following["kind"] == "literature" and required <= linked:
            joined += " " + following["text"]
    checks = {name: not failures for name, failures in diagnostics.items()}
    checks.update(
        required_papers=required <= {sources[ref]["key"] for ref in observed},
        context=required_refs <= observed,
        author_plan=any(
            sources[ref]["location"].startswith("experimental_log.md ") for ref in observed
        ),
        paired_results=consecutive,
        comparison_cue=consecutive
        and bool(re.search(rf"\b(?:{CUES[RELATION[case]]})\b", joined, re.I)),
    )
    return {
        "strict": all(checks.values()),
        "checks": checks,
        "flagged_rows": diagnostics,
        "result_rows": hit,
        "expected_direction": RELATION[case],
        "review": PROMPTS,
    }


class SynthesisSuite:
    version = 2
    inputs = staticmethod(inputs)

    def cases(self):
        return tuple(SELECTIONS)

    def evaluate(self, case, artifact):
        return evaluate_draft(case, self.inputs(case), artifact)


def adjudicate(evaluation, ratings):
    """Accept separate reviewer decisions only after locking the proposed text."""
    if (
        not isinstance(ratings, dict)
        or ratings.keys() != PROMPTS.keys()
        or any(type(v) is not bool for v in ratings.values())
    ):
        raise ValueError("Supply one independent boolean decision for each review question")
    return {
        "review": ratings,
        "scientific": all(ratings.values()),
        "combined": evaluation["strict"] and all(ratings.values()),
    }
