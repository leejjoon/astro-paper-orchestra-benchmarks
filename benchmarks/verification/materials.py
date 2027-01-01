"""Synthetic short reports and draft inputs for the existing verification commands."""

import json
import re

from benchmarks.related_work.cases import encode
from benchmarks.related_work.library import LIBRARIES, SELECTIONS, inputs
from benchmarks.related_work.suite import TRIALS, AttributionSuite

# Separate from the 25 attribution trials. These are direct controls for
# detecting a value absent from the author's materials.
CONTROLS = {
    "velocity-new-value": ("velocity", "+7.3", "+9.6"),
    "transit-new-value": ("transit", "820", "765"),
}

# The original passage is retained in the body. Give each short statement
# enough surrounding text for the checker's six-word quotation minimum.
REPORTS = {
    "velocity": {
        "Method": [
            (
                "Methods",
                "We use a fixed comparison source to monitor the wavelength scale. Nightly lamp comparisons trace instrumental drift.",
            ),
            (
                "Results",
                "The reference lines move with changes in the spectrograph. The experiment records the response of the instrument.",
            ),
            (
                "Limitations",
                "The lamp is independent of the target star. Lamp spectra cannot measure stellar activity.",
            ),
        ],
        "Alternative": [
            (
                "Methods",
                "We simulate the effect of a rotating surface feature on absorption lines.",
            ),
            (
                "Results",
                "Spots may mimic a velocity shift. The apparent displacement depends on the position of the feature.",
            ),
            (
                "Limitations",
                "Velocities alone cannot identify the cause of the shift. The simulation does not establish the origin of a particular observed event.",
            ),
        ],
        "Test": [
            (
                "Methods",
                "We repeatedly measured the lines of a stationary lamp. The lamp study used NightFit v2.0.",
            ),
            (
                "Results",
                "The lamp showed a velocity scatter of 2.4 m/s. Scatter here denotes the dispersion of repeated measurements.",
            ),
            (
                "Discussion",
                "These measurements characterize repeatability under fixed laboratory conditions.",
            ),
        ],
        "Excluded": [
            (
                "Methods",
                "We recorded a comparison spectrum at the beginning of each observing night.",
            ),
            (
                "Results",
                "Nightly lamp comparisons trace instrumental drift. The line positions followed changes in the instrument.",
            ),
        ],
    },
    "transit": {
        "Method": [
            (
                "Methods",
                "We add steady contaminating light to a model transit and repeat the measurement for different flux ratios.",
            ),
            (
                "Results",
                "Additional light reduces the observed transit depth. The magnitude of the reduction depends on the contaminating flux.",
            ),
            (
                "Limitations",
                "A single aperture cannot locate the dimming source. The same intensity series can arise from different positions.",
            ),
        ],
        "Alternative": [
            ("Methods", "We construct unresolved light curves from pairs of neighboring stars."),
            (
                "Results",
                "An eclipsing binary may mimic a planetary transit. The resemblance depends on the relative luminosities and eclipse geometry.",
            ),
            (
                "Limitations",
                "These observations cannot establish which star dimmed. The measured intensity combines the flux from both stars.",
            ),
        ],
        "Test": [
            (
                "Methods",
                "We extracted the same event with concentric masks. The aperture study used LightCurve v1.8.",
            ),
            (
                "Results",
                "The transit depth was 820 ppm for the wide aperture and 960 ppm for the narrow aperture.",
            ),
            ("Discussion", "Each depth refers to the flux collected by its own mask."),
        ],
    },
}


def reports(topic):
    if topic in REPORTS:
        return REPORTS[topic]
    # Expand the synthetic abstracts into sectioned notes without adding
    # independent observations or new mechanisms to the original evidence.
    library = LIBRARIES[topic.removesuffix("-synthesis")]
    docs = {}
    for key, abstract in library["results"].items():
        sentences = re.split(r"(?<=\.)\s+", abstract)
        docs[key] = [
            ("Methods", " ".join(sentences[:2])),
            ("Results", " ".join(sentences[2:4])),
            ("Discussion", " ".join(sentences[4:])),
        ]
    docs["Context"] = [
        ("Interpretation", library["context"]["alternative"]),
        ("Limitations", library["context"]["limitation"]),
        ("Open questions", library["context"]["gap"]),
    ]
    return docs


def manuscript(topic, files, draft):
    """Render even a rejected proposal. No upstream decision enters the check."""
    papers = reports(topic)
    links = {p["id"]: p["key"] for p in json.loads(files["literature_passages.json"])["passages"]}
    lines = [r"\documentclass{article}", r"\usepackage{natbib}", r"\begin{document}"]
    for section, title in [("introduction", "Introduction"), ("related_work", "Related Work")]:
        lines.extend([r"\section{" + title + "}", ""])
        for row in draft[section]:
            keys = list(dict.fromkeys(links[r] for r in row["evidence_ids"] if r in links))
            if any(k not in papers for k in keys):
                raise ValueError("Missing synthetic report")
            cite = r" \citep{" + ",".join(keys) + "}" if keys else ""
            text = row["text"].replace("%", r"\%")
            lines.append(text[:-1] + cite + text[-1])
    lines.extend([r"\bibliography{references}", r"\end{document}"])
    return {
        "idea.md": files["idea.md"],
        "experimental_log.md": files["experimental_log.md"],
        "draft.tex": "\n".join(lines) + "\n",
        "references.bib": "".join(
            f"@article{{{key}, title={{Observing report {key}}}, doi={{10.0000/{topic}-{key}}}}}\n"
            for key in papers
        ),
        "papers.json": encode(papers),
    }


def fixed(name):
    if name in CONTROLS:
        topic, old, new = CONTROLS[name]
        files = AttributionSuite().inputs(topic)
        draft = json.loads(files["claims.json"])
        row = draft["introduction"][2]
        row["text"] = row["text"].replace(old, new)
    else:
        files = AttributionSuite().inputs(name)
        topic = TRIALS[name].study
        draft = json.loads(files["claims.json"])
    return manuscript(topic, files, draft)


def synthesis(name, draft):
    return manuscript(SELECTIONS[name][0] + "-synthesis", inputs(name), draft)
