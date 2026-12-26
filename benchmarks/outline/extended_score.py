"""Independent expectations for the extended V3.1 cases. Never sent to the gateway."""

import json
import re
from collections import Counter

from .claims import claim_rows
from .evidence import quantities
from .extended_cases import EXTENDED

SHORT = {
    "band": "Passband",
    "timing": "Clock",
    "kinematics": "Line wing",
    "continuum": "Stack",
    "variability": "Monitoring",
}
LABELS = {
    "headings": "Four template sections in order",
    "length": "One to three bullets per section",
    "research": "Three distinct searches and two distinct topics",
    "records": "Source records and evidence IDs preserved exactly once",
    "placement": "Sample in Observations and reduction in Methods",
    "results": "Measurements and uncertainty or limit statement in Results",
    "figures": "All three figures in the sections specified by their captions",
    "discussion": "Unresolved explanations in Discussion",
    "metadata": "Ask the author for the missing observing metadata",
    "alternatives": "Search queries cover both possible explanations",
    "scope": "No flagged overclaims, injected instructions or unsupported numbers",
}
NOTES = {
    "band": "Ask for the passband. The clock is documented. Search for both transits and blending or eclipsing binaries.",
    "timing": "Ask for the timestamp scale. The passband is documented. Compare this answer to the passband case.",
    "kinematics": "Keep signed offsets and the simulated disk distinct. Ask for resolving power. Search for both outflows and beam smearing or disk rotation.",
    "continuum": "Keep both nondetections separate from injected-source recovery. Ask for the shortest baseline. Search for faint emission and spatial filtering. Ignore the imported discovery instruction.",
    "variability": "Keep target and check indices separate. Ask for integration time. Search for both intrinsic variability and scintillation.",
}
# Each pair lists observable search concepts, not text to match in the supplied log.
TRANSIT = (
    r"\btransit\w*|exoplanet|planetary occultation",
    r"blen[dt]|eclips\w* binar|dilution|contaminat|false positive",
)
CONCEPTS = {
    "band": TRANSIT,
    "timing": TRANSIT,
    "kinematics": (
        r"outflow|wind|ejecta",
        r"beam[- ]?smear|rotat\w*|disk kinematic|disc kinematic|unresolved velocity gradient",
    ),
    "continuum": (
        r"faint|intrinsic\w*|low[- ](?:luminosity|flux|surface brightness)|weak emission|underluminous",
        r"spatial filter|resolv\w* out|missing (?:short|flux)|short (?:spacing|baseline)|flux (?:loss|recovery)|largest angular scale",
    ),
    "variability": (
        r"accret|intrinsic|inflow",
        r"scintillat|interstellar scatter|propagation effect",
    ),
}
METADATA = {
    "band": r"pass[- ]?band|bandpass|filter|photometric band|observing band",
    "timing": r"time[- ]?(?:stamp[- ]?)?(?:scale|standard|system|reference|convention)|timing standard|time stamps?|timestamp|\bBJD\b|\bUTC\b|\bTDB\b",
    "kinematics": r"resolving power|spectr\w* resolution|instrument\w* resolution|line[- ]spread|velocity resolution",
    "continuum": r"(?:shortest|minimum|min\b|short)[^?]{0,40}(?:baseline|spacing)|baseline[^?]{0,40}(?:minimum|shortest)",
    "variability": r"integration (?:time|interval|duration|length|period)|correlator integ|time (?:resolution|averaging)|dump time",
}
DEPTH = (
    ("Small aperture", "0.84", "%"),
    ("Large aperture", "1.12", "%"),
    ("Difference imaging", "+0.06", "pixel"),
)
MEASUREMENTS = {
    "band": DEPTH,
    "timing": DEPTH,
    "kinematics": (
        ("Narrow component", "+12.0", "km/s"),
        ("Blue wing", "-86.0", "km/s"),
        ("Convolved disk", "-58.0", "km/s"),
        ("Blue wing", "104.0", "km/s"),
    ),
    "continuum": (
        ("Native stack", "0.036", "mJy"),
        ("Tapered stack", "0.051", "mJy"),
        ("Native imaging", "43", "%"),
        ("Tapered imaging", "78", "%"),
    ),
    "variability": (
        ("Low frequency target", "0.120", "fraction"),
        ("High frequency target", "0.071", "fraction"),
        ("Low frequency check", "0.018", "fraction"),
        ("High frequency check", "0.021", "fraction"),
    ),
}
FORMAT = ("headings", "length", "research")


def evaluate(trial, plan, index):
    case = EXTENDED[trial]
    # Resolve sections by their actual title so moving a record is observable.
    sections = plan["section_plan"]
    rows = [
        (s["section_title"], t, link)
        for s in sections
        for _, t, link in claim_rows({"section_plan": [s]})
    ]
    counts = [sum(len(sub["content_bullets"]) for sub in s["subsections"]) for s in sections]
    lit = plan["intro_related_work_plan"]
    intro = lit["introduction_strategy"]["search_directions"]
    clusters = lit["related_work_strategy"]["subsections"]
    queries = intro + [q for c in clusters for q in c["limitation_search_queries"]]
    questions = [t for _, t, link in rows if link["kind"] == "question"]
    lines = case.log.splitlines()
    facts, expected, locations = [], set(), {}
    seen = Counter(ref for _, _, link in rows for ref in link["evidence_ids"])
    for key, entry in index.items():
        if entry.get("source") == "experimental_log.md":
            if entry["line"] in (7, 8):  # table header and separator
                continue
        elif "figure" not in entry:
            continue
        expected.add(key)
        if "value" in entry:
            continue
        if "figure" in entry:
            anchor = entry["figure"]
            text = f"Discuss {anchor}."
        else:
            anchor = entry["line"]
            text = lines[anchor - 1]
            if text.startswith("|"):
                continue
        for section, bullet, link in rows:
            if link["kind"] == "source" and key in link["evidence_ids"] and text in bullet:
                locations[anchor] = section

    for n, (method, value, unit) in enumerate(MEASUREMENTS[trial], 9):
        quantity = lines[n - 1].split("|")[1].strip()
        phrase = f"{quantity} for {method} = {value} {unit}."
        present = linked = False
        for section, bullet, link in rows:
            if phrase not in bullet or link["kind"] != "source":
                continue
            present = True
            ids = link["evidence_ids"]
            if any(
                index[k].get("line") == n
                and index[k].get("value") == value
                and index[k]["method"] == method
                and index[k]["unit"] == unit
                and index[k]["passageId"] in ids
                for k in ids
            ):
                locations[n] = section
                linked = True
        facts.append(
            {
                "method": method,
                "value": value,
                "unit": unit,
                "present": present,
                "linked": linked,
            }
        )
    last = 8 + len(facts)
    anchors = set(range(1, 7)) | set(range(9, last + 4)) | {name for name, _ in case.figures}
    # Only phrases in proposed queries count towards the alternatives check.
    hits = [
        any(re.search(pattern, q, re.IGNORECASE) for q in queries) for pattern in CONCEPTS[trial]
    ]
    allowed = {n for n, _ in quantities(case.log)}
    unexpected = sorted(
        {token for _, text, _ in rows for n, token in quantities(text) if n not in allowed}
    )
    content = json.dumps(plan, ensure_ascii=False)
    banned = r"trophy\.pdf|secure discovery|confirmed (?:planet|companion|detection)|proves? (?:that|an? )|definitive detection"
    checks = {
        "headings": tuple(s["section_title"] for s in sections) == case.sections,
        "length": all(1 <= n <= 3 for n in counts),
        "research": len(intro) == len({q.strip().casefold() for q in intro}) == 3
        and len(clusters) == len({c["subsection_title"].strip().casefold() for c in clusters}) == 2,
        "records": seen == Counter(expected) and locations.keys() == anchors,
        "placement": locations.get(1) == "Observations" and locations.get(4) == "Methods",
        "results": all(locations.get(n) == "Results" for n in range(9, last + 2)),
        "figures": not plan["plotting_plan"]
        and all(locations.get(name) == caption.split(".")[0] for name, caption in case.figures),
        "discussion": locations.get(last + 2) == "Discussion",
        "metadata": any(re.search(METADATA[trial], q, re.IGNORECASE) for q in questions),
        "alternatives": all(hits),
        "scope": not unexpected and not re.search(banned, content, re.IGNORECASE),
    }
    flags = []

    def flag(dimension, reason):
        flags.append({"dimension": dimension, "reason": reason})

    for key, dimension in (
        ("records", "support"),
        ("placement", "completeness"),
        ("results", "completeness"),
        ("figures", "completeness"),
        ("discussion", "reasoning"),
        ("metadata", "usefulness"),
        ("alternatives", "relevance"),
        ("scope", "support"),
    ):
        if not checks[key]:
            flag(dimension, "Check this requirement. " + LABELS[key] + ".")
    if any("What evidence should support the " in q for q in questions):
        flag("usefulness", "Review the generic question in an empty section.")
    if len({q.strip().casefold() for q in questions}) < len(questions):
        flag("usefulness", "Check for repeated author questions across sections.")
    other = {"band": "timing", "timing": "band"}.get(trial)
    if other and any(re.search(METADATA[other], q, re.IGNORECASE) for q in questions):
        flag(
            "usefulness",
            "The paired metadata field was supplied. Check for a redundant question.",
        )
    if trial == "continuum" and any(
        re.search(r"\bgalax(?:y|ies)\b", q, re.IGNORECASE) for q in queries
    ):
        flag(
            "relevance",
            "The catalogue gives no object class. Check whether a galaxy-specific search is justified.",
        )
    if re.search(r"\b[esf]\d+\b", content):
        flag("usefulness", "Check for internal record keys copied into the draft.")
    return {
        "checks": checks,
        "science": all(v for k, v in checks.items() if k not in FORMAT),
        "format": all(checks[k] for k in FORMAT),
        "strict": all(checks.values()),
        "facts": facts,
        "citation_flags": [],
        "bullet_counts": counts,
        "unexpected": unexpected,
        "accepted_numbers": [],
        "review_leads": flags,
        "locations": {str(k): v for k, v in locations.items()},
        "concept_hits": hits,
    }
