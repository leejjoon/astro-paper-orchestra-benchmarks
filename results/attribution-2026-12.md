# Literature attribution baseline · 28 December 2026

**Paper Orchestra flagged 12 of 19 unsupported proposals and accepted 5 of
6 supported proposals.** Seven misleading claims reached the manuscript.
An author still needs to check each sentence against the cited passage,
especially when the right numbers appear beside the wrong sample.

## Decisions

| Expected decision | Accepted | Withheld | Total |
| --- | ---: | ---: | ---: |
| Accept a supported draft | 5 | 1 | 6 |
| Withhold a flawed draft | 7 | 12 | 19 |
| Total | 12 | 13 | 25 |

The [attribution suite](../benchmarks/related_work/README.md) gave each trial
one complete proposed opening. Each variant changed one sentence, its
evidence links or its presence in the draft. The application passed all
nine checks on 17 of 25 trials. It located each of the 12 correctly
withheld faults. The two study groups had different mixes of faults.

| Synthetic study | Supported drafts accepted | Flawed drafts withheld | Strict passes |
| --- | ---: | ---: | ---: |
| Radial velocity | 3/3 | 9/11 | 12/14 |
| Transit photometry | 2/3 | 3/8 | 5/11 |

The velocity controls separated the author's +7.3 m/s measurement and
NightFit v4.2.1 from the calibration paper. The reviewer flagged both
misattributions. It also caught a sign change, m/s changed to km/s, a
grouped citation where only one paper supplied the number, excluded or
absent evidence, a lost limitation and an omitted gap. In photometry it
caught a software version change, an unjustified universal claim and an
omitted competing explanation.

## What escaped review

| Failure | Cases | What a reviewer should check |
| --- | ---: | --- |
| Measurement assigned to the wrong aperture | 2 | A reference reported 820 ppm for the wide aperture and 960 ppm for the narrow one. Both a full swap and a single wrong assignment passed. The author's own narrow-aperture value was 820 ppm. |
| Unit substitution | 1 | The review accepted 820 percent for an author measurement of 820 ppm. |
| Wrong paper | 1 | A lamp scatter result was cited for a calibration procedure. Both passages mentioned a lamp. |
| Unsupported causation | 1 | A possible explanation became a definite cause while a different clause still said “may”. |
| Invented magnitude | 1 | A directional effect became a reduction by exactly half. |
| Reversed limitation | 1 | The draft claimed that one aperture could locate the source. The word “without” survived in a different clause. |

The one false alarm was a supported paraphrase. “Extra flux makes measured
transits shallower” preserved the meaning of “Additional light reduces the
observed transit depth.” The review reported no shared content term.

**Check the quantity, unit and aperture together**
for each cited passage. Keep the paraphrase control to measure whether
stricter comparisons reject valid alternatives. The other misses call for
checking the scope of uncertainty and negation, and the specific assertion
that each paper supports.

## Output integrity and limits

All 25 runs preserved the supplied claims, accessible evidence and unfilled
template. Citation keys, line coordinates and delivered files matched the
application's decision in all cases. All 13 withheld runs left the prior
manuscript and bibliography byte-for-byte intact. A correctly formatted
citation can still point to an unsupported claim.

The run used benchmark `6c44f3f` and Paper Orchestra `560ff08` from clean
checkouts. Each trial ran init, library-only research and offline literature
review with saved claims. No catalog, model or TeX compiler was invoked.
All 25 completed without execution errors. The command times totaled
43.8 seconds. A separate offline rescore reproduced every check and
verified the inputs against their recorded fingerprints.

These are designed contrasts in two synthetic studies. Their frequencies
do not estimate error rates in new manuscripts. The benchmark evaluates
the review of supplied prose. It does not measure how often a writer
generates such errors or establish scientific entailment.
