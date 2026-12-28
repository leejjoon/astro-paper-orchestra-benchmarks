"""Fixed, synthetic claim proposals. Expected decisions never enter the exported files."""

import json

from benchmarks.outline.materials import inventory

TEMPLATE = r"""\documentclass{article}
\usepackage{natbib}
\begin{document}
\title{Observing notes}
\section{Introduction}
%%%%%%%%% INTRODUCTION %%%%%%%%%
Author introduction pending review.
%%%%%%%%% INTRODUCTION %%%%%%%%%
\section{Related Work}
%%%%%%%%% RELATED WORK %%%%%%%%%
Author comparison pending review.
%%%%%%%%% RELATED WORK %%%%%%%%%
\section{Methods}
Keep this author paragraph.
\bibliographystyle{plainnat}
\bibliography{references}
\end{document}
"""
PRIOR_BIB = "% Author bibliography pending review.\n"

# Each passage belongs to a particular paper. A fourth, excluded record checks filtering.
STUDIES = {
    "velocity": {
        "idea": "Could wavelength drift explain our velocity shift?",
        "log": [
            "We measured a velocity shift of +7.3 m/s for the target.",
            "We processed the spectra with NightFit v4.2.1.",
        ],
        "titles": ["Tracing wavelength drift", "Velocity signals from spots", "Lamp stability"],
        "passages": [
            (
                "ref-method",
                "Method",
                "method",
                "Nightly lamp comparisons trace instrumental drift.",
            ),
            ("ref-limit", "Method", "limitation", "Lamp spectra cannot measure stellar activity."),
            ("ref-other", "Alternative", "alternative", "Spots may mimic a velocity shift."),
            (
                "ref-gap",
                "Alternative",
                "gap",
                "Velocities alone cannot identify the cause of the shift.",
            ),
            ("ref-test", "Test", "result", "The lamp showed a velocity scatter of 2.4 m/s."),
            ("ref-version", "Test", "method", "The lamp study used NightFit v2.0."),
        ],
    },
    "transit": {
        "idea": "Does the photometric aperture affect the inferred transit depth?",
        "log": [
            "We measured a transit depth of 820 ppm in the narrow aperture.",
            "We used LightCurve v1.8 to extract the photometry.",
        ],
        "titles": ["Dilution of transits", "Unresolved binary stars", "Aperture tests"],
        "passages": [
            (
                "ref-method",
                "Method",
                "method",
                "Additional light reduces the observed transit depth.",
            ),
            (
                "ref-limit",
                "Method",
                "limitation",
                "A single aperture cannot locate the dimming source.",
            ),
            (
                "ref-other",
                "Alternative",
                "alternative",
                "An eclipsing binary may mimic a planetary transit.",
            ),
            (
                "ref-gap",
                "Alternative",
                "gap",
                "These observations cannot establish which star dimmed.",
            ),
            (
                "ref-test",
                "Test",
                "result",
                "The transit depth was 820 ppm for the wide aperture and 960 ppm for the narrow aperture.",
            ),
            ("ref-version", "Test", "method", "The aperture study used LightCurve v1.8."),
        ],
    },
}

KEYS = ("Method", "Alternative", "Test", "Excluded")


def encode(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def author_sources(files):
    report = inventory(
        idea=files["idea.md"], experimental_log=files["experimental_log.md"], user_figures=[]
    )
    return {
        p["id"]: {
            "key": None,
            "role": "author",
            "text": p["text"],
            "location": f"{p['source']} line {p['line']}",
        }
        for p in report["passages"]
    }


def proposal(text, *ids, kind="literature"):
    return {"text": text, "kind": kind, "evidence_ids": list(ids)}


def inputs(study):
    s = STUDIES[study]
    titles = dict(zip(KEYS, [*s["titles"], "Unreviewed reductions"], strict=True))
    passages = [
        {"id": ref, "key": key, "role": role, "location": f"Paragraph {i}", "text": text}
        for i, (ref, key, role, text) in enumerate(s["passages"], 1)
    ]
    passages.append(
        {
            "id": "ref-excluded",
            "key": "Excluded",
            "role": "method",
            "location": "Appendix",
            "text": passages[0]["text"],
        }
    )
    files = {
        "idea.md": s["idea"] + "\n",
        "experimental_log.md": "\n".join(s["log"]) + "\n",
        "literature_passages.json": encode({"passages": passages}),
        "citation_policy.yaml": (
            "default: may_cite\npapers:\n  Method:\n    policy: must_cite\n"
            "  Excluded:\n    policy: excluded\n"
        ),
        "references.bib": "".join(
            f"@article{{{key}, title={{{title}}}, author={{Example, A.}}, year={{2020}}}}\n"
            for key, title in titles.items()
        ),
        "outline.json": encode(
            {
                "intro_related_work_plan": {
                    "introduction_strategy": {"hook_hypothesis": s["idea"]}
                },
                "section_plan": [],
            }
        ),
        "template.tex": TEMPLATE,
        "guidelines.md": "Keep the two opening sections and the author's Methods paragraph.\n",
        "prior.bib": PRIOR_BIB,
        "scenario.json": encode({"cutoff": "2024-01", "mode": "library-only"}),
    }
    author = [
        proposal(row["text"], ref, kind="author") for ref, row in author_sources(files).items()
    ]
    refs = [proposal(row["text"], row["id"]) for row in passages]
    draft = {"introduction": [author[0], refs[0], *author[1:]], "related_work": refs[1:6]}
    return files, draft
