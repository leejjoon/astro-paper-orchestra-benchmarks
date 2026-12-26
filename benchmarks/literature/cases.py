"""A fixed velocity study. All prose and the simulated catalog rankings are synthetic."""

import json

DRIFT = "HARPS radial velocities nightly zero point corrections"
ACTIVITY = "stellar activity radial velocities spots plages"
EMPTY = "stable comparison target null control"
FAILED = "independent calibration drift diagnostics"
CUTOFF = "2024-01"

# Real identifiers. The short descriptions are original summaries for controlled replay.
TRIFONOV = "10.1051/0004-6361/201936686"
COFFINET = "10.1051/0004-6361/201833272"
CERSULLO = "10.1051/0004-6361/201833852"
DUMUSQUE = "10.1088/0004-637x/796/2/132"
BOISSE = "10.1051/0004-6361/201219115"
EXCLUDED = "10.1111/j.1365-2966.2011.19960.x"
# Invented controls are confined to the offline catalog.
DISTRACTOR = "10.0000/graphite"
FUTURE = "10.0000/late"
MISSING = "10.0000/unavailable"
AMBIGUOUS = "10.0000/ambiguous"

OUTLINE = {
    "intro_related_work_plan": {
        "introduction_strategy": {
            "hook_hypothesis": "Why did the target velocity change between nights?",
            "problem_gap_hypothesis": "Did a reference drift bias the fixed calibration?",
            "search_directions": [DRIFT],
        },
        "related_work_strategy": {
            "subsections": [
                {
                    "subsection_title": "Intrinsic variability",
                    "limitation_hypothesis": "Can surface activity mimic the remaining shift?",
                    "limitation_search_queries": [ACTIVITY],
                }
            ]
        },
    },
    "section_plan": [
        {"section_title": "Methods", "subsections": [{"subsection_title": "Calibration"}]}
    ],
}


def paper(doi, title, year, abstract=""):
    return {"doi": doi, "title": title, "year": year, "abstract": abstract}


def catalog():
    drift = paper(
        TRIFONOV,
        "Public HARPS radial velocity database corrected for systematic errors",
        2020,
        "Nightly zero points are estimated using multiple stars observed with HARPS.",
    )
    calibration = paper(
        COFFINET,
        "New wavelength calibration of the HARPS spectrograph",
        2019,
        "The wavelength solution accounts for HARPS detector geometry.",
    )
    spots = paper(
        DUMUSQUE,
        "SOAP 2.0",
        2014,
        "Simulations predict how stellar spots and plages affect measured velocities.",
    )
    # The extra term in the graphite paper is a tempting but irrelevant lexical match.
    unrelated = paper(
        DISTRACTOR,
        "Zero point corrections in graphite",
        2018,
        "Vibrational corrections change the calculated binding energy.",
    )
    rejected = paper(
        EXCLUDED,
        "Photometric velocity predictions",
        2012,
        "A stellar activity model using photometry.",
    )
    late = paper(
        FUTURE,
        "New stellar activity diagnostic",
        2024,
        "Separating spots from genuine velocity shifts.",
    )
    late["publicationDate"] = "2024-01-01"
    return {
        "search": {
            DRIFT: [drift, unrelated, calibration],
            ACTIVITY: [spots, drift, rejected, late],
            EMPTY: [],
        },
        "identifier": {
            "doi:" + MISSING: [],
            "doi:" + AMBIGUOUS: [
                paper(AMBIGUOUS, "Calibration A", 2020),
                paper(AMBIGUOUS, "Calibration B", 2021),
            ],
        },
        "citation": {
            "doi:" + DUMUSQUE: [paper(BOISSE, "SOAP", 2012), rejected],
        },
    }


def encode(data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def inputs(case):
    config = {
        "cutoff": CUTOFF,
        "outage": case == "outage",
        "mode": "automatic" if case == "automatic" else "assisted",
        "queries": [EMPTY] + ([FAILED] if case == "outage" else []),
        "follow": [],
    }
    files = {
        "idea.md": "Separate an instrumental shift from changes on a rotating star.\n",
        "experimental_log.md": (
            "Simulated velocities. Fixed calibration gives +6 m/s for the star and "
            "+4 m/s for a stable comparison. Nightly correction leaves +2 m/s. "
            "The residual alone cannot establish the cause.\n"
        ),
        "outline.json": encode(OUTLINE),
        "must_cite.bib": (
            "@article{Etalon,\n  title={New wavelength calibration for echelle spectrographs "
            "using Fabry-Pérot etalons},\n  author={Cersullo and others},\n"
            f"  year={{2019}}, doi={{{CERSULLO}}}, note={{Calibration method only.}}\n}}\n"
        ),
        "references.txt": f"{MISSING}\n{AMBIGUOUS}\n",
        "citation_policy.yaml": (
            f"papers:\n  doi:{EXCLUDED}:\n    policy: excluded\n    note: No photometry for this target.\n"
        ),
        "catalog.json": encode(catalog()),
    }
    if case == "reviewed":
        # Apply edits after first discovery, then repeat with reversed rankings.
        files["decisions.yaml"] = (
            f"  doi:{TRIFONOV}:\n    policy: may_cite\n    note: Compare nightly offsets.\n"
            f"  doi:{DUMUSQUE}:\n    policy: may_cite\n    sections: [Discussion]\n"
        )
        config["follow"] = [DUMUSQUE]
    files["scenario.json"] = encode(config)
    return files
