# Model-assisted attribution review · 28 December 2026

**The strongest hybrid caught 18 of 19 misleading openings.** It sent the
remaining flawed draft and one valid draft to the author for review. It
also rejected a valid paraphrase. Each of the three hybrids caught at
least five of the seven faults that passed the [application rules](attribution-2026-12.md).

## Decisions on the same 25 openings

Six proposals were supported and 19 contained one deliberate fault. The
hybrid first withheld drafts flagged by the rules. It then used the model
verdict on the 12 remaining drafts. Each model also reviewed all 25 drafts
independently, allowing both comparisons from the same calls.

| Reviewer | Valid kept | False alarms | Faults caught | Faults accepted | Unresolved | Correct / 25 | Correct with exact location |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Rules | 5 | 1 | 12 | 7 | 0 | 17 | 17 |
| A | 4 | 1 | 13 | 3 | 4 | 17 | 15 |
| B | 4 | 1 | 14 | 2 | 4 | 18 | 16 |
| C | 4 | 0 | 15 | 0 | 6 | 19 | 18 |
| Rules + A | 4 | 1 | 17 | 2 | 1 | 21 | 20 |
| Rules + B | 3 | 2 | 18 | 0 | 2 | 21 | 20 |
| Rules + C | 4 | 1 | 18 | 0 | 2 | 22 | 21 |

Unresolved drafts earn no credit. Their author needs to check the evidence.
For Rules + A, one valid draft was unresolved. For each other hybrid,
one valid draft and one flawed draft were unresolved. The rules' false
alarm on a supported paraphrase persisted in every hybrid.

An exact location requires a supported opening with no flags, the faulty
row alone, or the missing passage ID for an omission. A reviewer can still
explain the right decision incorrectly. One explanation confused the wide
and narrow aperture values while correctly flagging the sentence. Others
mistook reference excerpts for the author's own methods. Keep the original
passages beside each proposed change.

### What the second review added

| Model | Additional faults caught / 7 | Of these, located exactly | Accepted despite fault | Unresolved |
| --- | ---: | ---: | ---: | ---: |
| A | 5 | 4 | 2 | 0 |
| B | 6 | 5 | 0 | 1 |
| C | 6 | 5 | 0 | 1 |

Every model flagged unsupported causation, an invented magnitude and a swap
of measurements between apertures. A still accepted percent in place of ppm
and a reversal of what one aperture could establish. B ran out of tokens on
a wrong-aperture claim. C did so on an incorrect paper link.

## Writing from the sources

The writers received the application's passage prompt, plan, guidelines,
required paper and eligible passages. They received no example drafts.
The adapter requested structured JSON. Each completed opening was checked
with the application renderer and replayed through the offline CLI.

| Writer | Completed / 2 | Passed rules | Sentences matching a linked passage |
| --- | ---: | ---: | ---: |
| A | 2 | 2 | 16/17 |
| B | 2 | 2 | 18/18 |
| C | 0 | 0 | No output |

I checked the 35 completed sentences against the linked evidence. The
measurements, signs, units, software versions and qualifications were
supported. One opening omitted an optional reference's software version.
After normalizing whitespace, 34 sentences reproduced a passage verbatim.
These short inputs offer little evidence about synthesis across papers.
Both C drafts reached the output ceiling.

## Scope and reproducibility

The [experiment](../benchmarks/related_work/README.md#compare-writers-and-reviewers)
used three internal models, labeled A, B and C in private manifest order.
A used provider defaults for reasoning effort. B and C used low effort.
All used streaming, a 4,096-token output ceiling and one attempt per request.
Across 75 reviews, 13 reached the token limit and one response contained an
empty passage ID. The remaining 61 delivered usable decisions. Total usage
for all 81 calls was 84,657 input and 210,635 output tokens. Configured
usage charges were zero.

Collection used benchmark `1ddd38b`, Paper Orchestra `560ff08` and the
SciCollab provider client at `0f85071`. Offline scoring at `bade109`
verified the messages, input fingerprints and baseline artifacts before
combining decisions. The study used two synthetic evidence sets with
correlated variants. A one-decision difference does not establish a
general model ranking. Test new studies and longer passages before using
these decisions to approve manuscript changes.
