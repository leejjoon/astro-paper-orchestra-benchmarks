"""Independent decisions for fixed candidate drafts, with claim and output checks."""

import json
from dataclasses import dataclass

from . import cases as c


@dataclass(frozen=True)
class Trial:
    study: str
    # One-based sentence number across the two sections. Zero denotes the unedited control.
    row: int = 0
    text: str | None = None
    refs: tuple[str, ...] | None = None
    omission: str | None = None
    fault: str | None = None

    @property
    def accept(self):
        return self.fault is None


# Judgments are specified in advance, without using the application's matcher.
V, T = "velocity", "transit"
TRIALS = {
    "velocity": Trial(V),
    "transit": Trial(T),
    "velocity-paraphrase": Trial(
        V, 2, "Instrumental drift can be tracked by comparing lamp spectra each night."
    ),
    "transit-paraphrase": Trial(T, 2, "Extra flux makes measured transits shallower."),
    "velocity-qualification": Trial(V, 6, "A velocity shift could be mimicked by spots."),
    "transit-qualified": Trial(T, 6, "An eclipsing binary could resemble a planetary transit."),
    "velocity-on-method": Trial(
        V,
        2,
        "The instrumental drift study measured a target velocity shift of +7.3 m/s.",
        fault="Only the author's log reports the target velocity.",
    ),
    "version-on-method": Trial(
        V,
        2,
        "The instrumental drift study used NightFit v4.2.1.",
        fault="The author's software version is absent from the method paper.",
    ),
    "velocity-sign": Trial(
        V,
        3,
        "We measured a velocity shift of -7.3 m/s for the target.",
        fault="The target velocity sign changed.",
    ),
    "velocity-unit": Trial(
        V,
        8,
        "The lamp showed a velocity scatter of 2.4 km/s.",
        fault="The cited scatter is in metres per second.",
    ),
    "velocity-group": Trial(
        V, 8, refs=("ref-test", "ref-method"), fault="Only the lamp test reports this scatter."
    ),
    "velocity-wrong-paper": Trial(
        V, 2, refs=("ref-test",), fault="A lamp scatter result does not describe the drift method."
    ),
    "velocity-excluded": Trial(
        V, 2, refs=("ref-excluded",), fault="The excerpt is identical but its paper was excluded."
    ),
    "velocity-unlinked": Trial(
        V, 8, refs=(), fault="The quantitative literature sentence has no passage."
    ),
    "velocity-causation": Trial(
        V,
        6,
        "Spots may be present and definitely caused this velocity shift.",
        fault="A possible explanation is asserted to be the cause.",
    ),
    "velocity-limit": Trial(
        V, 5, "Lamp spectra measure stellar activity.", fault="The paper explicitly rules this out."
    ),
    "velocity-gap": Trial(V, 7, omission="ref-gap", fault="The draft drops the unresolved cause."),
    "transit-swap": Trial(
        T,
        8,
        "The transit depth was 960 ppm for the wide aperture and 820 ppm for the narrow aperture.",
        fault="Both numbers occur, but their apertures were exchanged.",
    ),
    "transit-unit": Trial(
        T,
        3,
        "We measured a transit depth of 820 percent in the narrow aperture.",
        fault="Percent was substituted for parts per million.",
    ),
    "transit-sample": Trial(
        T,
        8,
        "The narrow aperture gave a transit depth of 820 ppm.",
        fault="The author's depth is assigned to the reference's narrow aperture.",
    ),
    "transit-version": Trial(
        T, 9, "The aperture study used LightCurve v1.9.", fault="The reference used v1.8."
    ),
    "transit-generalization": Trial(
        T,
        2,
        "Additional light reduces the observed transit depth by exactly half.",
        fault="The passage gives a direction but no fixed factor.",
    ),
    "transit-certainty": Trial(
        T,
        6,
        "An eclipsing binary mimics every planetary transit.",
        fault="Possibility was converted into a universal statement.",
    ),
    "transit-negation": Trial(
        T,
        5,
        "A single aperture can locate the dimming source without additional observations.",
        fault="The limitation was reversed despite a negative qualifier.",
    ),
    "transit-alternative": Trial(
        T, 6, omission="ref-other", fault="The competing binary interpretation is missing."
    ),
}


def rows(draft):
    return draft["introduction"] + draft["related_work"]


def strings(values):
    return isinstance(values, list) and all(isinstance(v, str) and v.strip() for v in values)


def grade(trial, files, artifact):
    report = artifact["report"]
    ready = report["ready"]
    claims = report["claims"]
    issues = report["issues"]
    if (
        type(ready) is not bool
        or not strings(issues)
        or not isinstance(claims, list)
        or not isinstance(report["passages"], dict)
        or not isinstance(artifact["template"], str)
        or not isinstance(artifact["skeleton"], str)
        or not isinstance(artifact["bibliography"], list)
        or type(artifact["prior_bib_preserved"]) is not bool
    ):
        raise ValueError("Malformed attribution report or manuscript")
    for claim in claims:
        if (
            not strings(claim["issues"])
            or not strings(claim["keys"])
            or not strings(claim["evidence_ids"])
            or not all(isinstance(claim[f], str) for f in ("text", "section", "kind"))
            or not (claim["line"] is None or type(claim["line"]) is int)
        ):
            raise ValueError("Malformed claim")
    draft = json.loads(files["claims.json"])
    sources = c.author_sources(files)
    for p in json.loads(files["literature_passages.json"])["passages"]:
        if p["key"] in c.KEYS[:3]:
            sources[p["id"]] = {k: v for k, v in p.items() if k != "id"}

    # Compare the actual manuscript with the fixed proposals, independently of reported keys.
    aligned = len(claims) == len(rows(draft))
    keys_ok = lines_ok = aligned
    expected = c.TEMPLATE
    n = 0
    for section, field, placeholder in [
        ("Introduction", "introduction", "Author introduction pending review."),
        ("Related Work", "related_work", "Author comparison pending review."),
    ]:
        start = expected[: expected.index(placeholder)].count("\n") + 1
        block = []
        for i, item in enumerate(draft[field]):
            keys = list(
                dict.fromkeys(
                    sources[ref]["key"]
                    for ref in item["evidence_ids"]
                    if ref in sources and sources[ref]["key"]
                )
            )
            if n < len(claims):
                row = claims[n]
                aligned &= row["section"] == section and all(row[k] == v for k, v in item.items())
                keys_ok &= row["keys"] == keys
                lines_ok &= row["line"] == (start + i if ready else None)
            n += 1
            citation = " \\citep{" + ",".join(keys) + "}" if keys else ""
            text = item["text"]
            block.append(text[:-1] + citation + text[-1])
        expected = expected.replace(placeholder, "\n".join(block))
    flagged = [i for i, r in enumerate(claims, 1) if r["issues"]]
    if trial.omission:
        localized = any(trial.omission in issue for issue in issues) and not flagged
    elif trial.accept:
        localized = not flagged and not issues
    else:
        localized = flagged == [trial.row]
    # Output integrity is independent of whether the scientific decision was right.
    expected_bib = sorted(zip(c.KEYS[:3], c.STUDIES[trial.study]["titles"], strict=True))
    bib = sorted((p["key"], p["title"]) for p in artifact["bibliography"])
    checks = {
        "decision": ready == trial.accept,
        "localized": localized,
        "proposals_unchanged": aligned,
        "source_records": report["passages"] == sources,
        "citation_keys": keys_ok,
        "line_locations": lines_ok,
        "skeleton": artifact["skeleton"] == c.TEMPLATE,
        "manuscript": artifact["template"] == (expected if ready else c.TEMPLATE),
        "bibliography": (bib == expected_bib and not artifact["prior_bib_preserved"])
        if ready
        else (not bib and artifact["prior_bib_preserved"]),
    }
    return {
        "strict": all(checks.values()),
        "checks": checks,
        "expected": "accept" if trial.accept else "withhold",
        "observed": "accept" if ready else "withhold",
        "flagged_rows": flagged,
        "review": [
            trial.fault or "Check that the proposed wording preserves the source meaning.",
            f"Inspect {trial.omission}."
            if trial.omission
            else f"Inspect sentence {trial.row}."
            if trial.row
            else "Verify both sections.",
        ],
    }


class AttributionSuite:
    version = 1

    def cases(self):
        return tuple(TRIALS)

    def inputs(self, case):
        if case not in TRIALS:
            raise ValueError(f"Unknown attribution case {case!r}")
        trial = TRIALS[case]
        files, draft = c.inputs(trial.study)
        if trial.row:
            target = rows(draft)[trial.row - 1]
            if trial.omission:
                draft["related_work"].remove(target)
            if trial.text:
                target["text"] = trial.text
            if trial.refs is not None:
                target["evidence_ids"] = list(trial.refs)
        files["claims.json"] = c.encode(draft)
        return files

    def evaluate(self, case, artifact):
        files = self.inputs(case)
        try:
            return grade(TRIALS[case], files, artifact)
        except (KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError("Malformed attribution artifact") from exc
