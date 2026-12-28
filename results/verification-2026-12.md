# Manuscript verification · 29 December 2026

**Full-paper citation checking flagged all five flaws that passed the
opening review.** Those cases involved a wrong paper, an unjustified cause,
a swap of two depths, a measurement assigned to the wrong aperture and an
invented factor of two. In the aperture cases the numbers themselves were
correct. Checking which measurement belonged to which sample made the
difference.

## How the checks overlap

We rendered all 25 [attribution proposals](../benchmarks/related_work/README.md),
even those withheld by Paper Orchestra. Nineteen were flawed and six were
supported. The opening review used application revision `c36a8f1`, which
includes validation changes made after the [earlier baseline](attribution-2026-12.md).
Each of the two studies has several closely related variants.

| Check at c36a8f1 | Flaws flagged / 19 | Supported drafts flagged / 6 |
| --- | ---: | ---: |
| Opening review | 14 | 1 |
| Citation support | 12 | 0 |
| Numerical check against author materials | 0 | 6 |
| Citation or numerical check | 12 | 6 |
| Opening review or citation support | 19 | 1 |

For the two manuscript checks a hit requires a new warning at the affected
sentence relative to the unchanged study draft. The right column counts
any warning on a supported draft. Seven flaws triggered both opening
review and citation checking. Combining their flags is a retrospective
calculation. The application does not automatically run these stages as a
single decision. The supported paraphrase withheld by opening review
remains a false alarm under that rule.

**Citation support.** Of 13 faults involving an actual citation and its
scientific claim, 12 triggered a partial or negative verdict. In the miss,
a possibility became a universal assertion. The checker judged the next
sentence instead. In another draft it correctly caught a wrong velocity
unit but repeated that verdict for an adjacent software version. A verified
quote alone cannot establish that the model judged the right sentence.

The six other faults involved two author measurements, two omitted
statements, one missing citation and one excluded paper whose text actually
supported the claim. Keep library permissions, required content and evidence
links in opening review. A citation checker sees only citations that
appear in the draft.

**Numerical checks.** Each supported draft contained a literature value
absent from the author's log. Four flawed drafts had a warning at the
affected line that was also present on the unchanged draft. None counted
as a new signal. Two separate controls introduced genuinely new author
values and both were flagged. Citation number hints localized two faults
already found by semantic review. As a measure of review burden, only 4 of
25 original reports met the [single-draft strict rule](../benchmarks/verification/README.md),
which disallows warnings on unrelated lines but cannot discount an existing
warning on the target line.

## Eight previously rated openings

The [synthesis pilot](synthesis-2026-12.md) supplied eight completed drafts.
Three received citation alerts and two others had incomplete decisions.
Of five drafts with evidence problems in the earlier blinded AI review,
two received alerts, one had an incomplete decision and two received
neither. One draft that passed the earlier review received three warnings
about the same claim under different sentence IDs. The two reviews ask
different questions. Whole-paper support can coexist with an incorrect
link to a specific passage or a missing scientific comparison.

The numerical check produced 34 warnings across these drafts. All occurred
on cited lines. Two were correctly derived differences absent verbatim
from the reports. Check ownership and arithmetic before editing a value.

## Follow-up at 1c2dec9

- Repeating the numerical pass on the same inputs caught the author sign
  reversal and the change from ppm to percent. Keeping the original
  citation verdicts fixed gives 14 of 19 new localized warnings across
  the two manuscript checks. All six supported drafts still have literature
  values to review.
- Eight selected paper reads tested the revised sentence targeting on
  16 citation occurrences. The checker caught the universal assertion,
  preserved the warning on unwarranted causation and cleared both qualified
  paraphrases. It isolated the wrong unit and cleared the adjacent software
  version. It separated the three claims in the supported synthesis draft.
  It also resolved all three previously missing verdicts, including a
  qualification lost when “most” became “all”.

These were selected diagnostics on the same material. They do not provide
a fresh accuracy estimate. No follow-up replaced a baseline response.

## Collection and limits

[Verification v1](../benchmarks/verification/README.md) used benchmark
revision `3207abf` for collection and one internal model in full mode with
structured output, default reasoning settings and an 8,192-token output
limit. Its inputs were short, invented reports. The synthesis reports
consisted of the original synthetic abstract sentences grouped by section.
The experiment tests the checker under controlled access to text.
It cannot predict performance on real papers, long contexts or incomplete
libraries.

| Run | Drafts | Citation occurrences | Cache hits | Completed reads / attempted | Reported input / output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 35 | 207 | 117 | 53 / 54 | 48,835 / 126,523 |
| Selected follow-up | 8 | 16 | 0 | 8 / 8 | 8,495 / 16,528 |

One timed-out read left two citations unresolved. A completed response
with changed claim IDs left one more unresolved. Usage covers responses
with reported counts. The provider recorded zero charges. Offline replay
from the saved replies reproduced all 35 original reports, including
cached decisions and failures.
