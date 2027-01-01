"""Invented astronomy abstracts. Each pair changes only the researcher's selection."""

import json

from .cases import author_sources, encode

BRIEF = (
    "Write an opening in your own words. In Related Work compare the two numerical studies "
    "in consecutive sentences, one study per sentence. Give each sample name and both values "
    "with units. Explicitly connect the sentences to say whether the changes run in the same "
    "or opposite directions. Discuss why the studies need not have the same outcome, a plausible "
    "alternative and what remains unknown. Motivate the planned test from that uncertainty. "
    "No new observations have been made. Avoid priority claims."
)

# Each result passage is a complete abstract. The interpretation paper is split at
# sentence boundaries to give its alternative, limitation and gap stable locators.
LIBRARIES = {
    "aperture": {
        "idea": "Which star dims during the transit in our crowded field?",
        "plan": "We plan resolved time-series imaging to identify the dimming star.",
        "results": {
            "Birch": (
                "We examined the return of a transit signal in the Birch field after a nearby "
                "source was detected in archived images. The same exposures were reduced with "
                "two concentric masks and a common sky annulus. The narrow aperture yielded "
                "a transit depth of 940 ppm. Admitting the nearby source in the wide aperture "
                "gave 610 ppm. The pointing remained stable throughout the event. Neither "
                "extraction separated the stars at minimum light."
            ),
            "Cedar": (
                "An unresolved pair dominates the Cedar field. The wide aperture includes a "
                "faint companion outside the central mask. For an identical set of exposures "
                "we obtained a wide-aperture transit depth of 760 ppm. Reducing the aperture "
                "to the narrow mask gave 520 ppm. A second reduction using a different sky "
                "estimate preserved the ordering. The companion fell below the detection "
                "threshold in individual frames, precluding a separate light curve."
            ),
            "Maple": (
                "The Maple field contains a close pair superposed on diffuse emission. "
                "We used a background map from adjacent pointings and measured both stars "
                "together in the wide aperture. The transit depth in this reduction was "
                "430 ppm. The narrow aperture around the brighter star returned 810 ppm "
                "for the same event. Similar residual patterns were present in both fits. "
                "The survey images provide no separate timing information for the companion."
            ),
        },
        "context": {
            "alternative": (
                "In a crowded field, light from a steady neighbor may dilute a transit as "
                "the aperture widens. An eclipsing neighbor could instead deepen the measured "
                "event when more of its variable light enters the aperture."
            ),
            "limitation": (
                "Unresolved aperture photometry alone cannot locate the dimming source, "
                "even when the change in depth is reproducible across reductions."
            ),
            "gap": "It remains unknown which star dims in a new unresolved pair without spatially resolved time series.",
        },
    },
    "velocity": {
        "idea": "Does the activity signal evolve between observing seasons in our target sample?",
        "plan": "We plan simultaneous spectroscopy and photometry across seasons to track changes in stellar activity.",
        "results": {
            "Dune": (
                "We estimated a velocity correction from an activity indicator for the Dune "
                "sample of slowly rotating stars. The coefficients were held fixed after "
                "training on the first season. On a separate season the uncorrected velocity "
                "scatter was 6.2 m/s. After correction the scatter fell to 3.8 m/s. We used "
                "the same nights for both estimates and removed no outlying epochs. The "
                "activity indicator retained a stable phase throughout the campaign."
            ),
            "Reef": (
                "For the Reef sample of rapidly rotating stars we fitted an activity correction "
                "on the discovery season and transferred it to a later season. The corrected "
                "velocity scatter in the later observations was 4.1 m/s. Before correction the "
                "same observations had a scatter of 7.5 m/s. The sampling was concentrated "
                "near the start of the season. Light curves were unavailable for most of the "
                "stars, preventing a direct comparison of rotation phases."
            ),
            "Ridge": (
                "The Ridge sample spans active stars with sparse observations near conjunction. "
                "A correction trained on the first season was applied without refitting to a "
                "later season. We measured 8.4 m/s of velocity scatter after correction in "
                "that later season. The uncorrected scatter for the identical epochs was "
                "5.3 m/s. The activity indicator changed phase between seasons. The observing "
                "cadence also changed during this interval."
            ),
        },
        "context": {
            "alternative": (
                "A shift in activity phase may undermine the transfer of a velocity correction "
                "between seasons. Sparse sampling could also change the apparent scatter "
                "without a physical change in stellar activity."
            ),
            "limitation": (
                "Velocity scatter alone cannot distinguish a change in stellar activity from "
                "a change in sampling when the cadence varies between observing seasons."
            ),
            "gap": "Whether activity evolves between seasons in a new stellar sample remains uncertain without a contemporaneous activity record.",
        },
    },
}

# (library, additional required key). The first result is always required.
SELECTIONS = {
    "aperture-a": ("aperture", "Cedar"),
    "velocity-a": ("velocity", "Reef"),
    "aperture-b": ("aperture", "Maple"),
    "velocity-b": ("velocity", "Ridge"),
}


def inputs(case):
    if case not in SELECTIONS:
        raise ValueError(f"Unknown synthesis case {case!r}")
    topic, selected = SELECTIONS[case]
    study = LIBRARIES[topic]
    results = study["results"]
    required = {next(iter(results)), selected}
    policy = {k: "must_cite" if k in required else "excluded" for k in results}
    policy["Context"] = "may_cite"
    passages = [
        {
            "id": f"ref-{key.lower()}",
            "key": key,
            "role": "result",
            "location": "Abstract",
            "text": text,
        }
        for key, text in results.items()
    ]
    for role, text in study["context"].items():
        passages.append(
            {
                "id": f"ref-{role}",
                "key": "Context",
                "role": role,
                "location": f"Abstract, paragraph {len(passages) - len(results) + 1}",
                "text": text,
            }
        )
    return {
        "idea.md": study["idea"] + "\n",
        "experimental_log.md": study["plan"] + "\n",
        "guidelines.md": BRIEF + "\n",
        "outline.json": encode(
            {
                "intro_related_work_plan": {
                    "introduction_strategy": {"hook_hypothesis": study["idea"]}
                }
            }
        ),
        "literature_passages.json": encode({"passages": passages}),
        "policy.json": encode(policy),
    }


def eligible(files):
    policy = json.loads(files["policy.json"])
    papers = {k: {"policy": v} for k, v in policy.items() if v != "excluded"}
    sources = {}
    for item in json.loads(files["literature_passages.json"])["passages"]:
        if item["key"] in papers:
            sources[item.pop("id")] = item
    sources.update(author_sources(files))
    return papers, sources
