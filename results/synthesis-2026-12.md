# Literature synthesis pilot · 29 December 2026

**All eight completed drafts cited both approved result papers. Five made
the correct comparison explicit. One passed the full scientific review.**
In the other three comparisons, readers had to work out the relationship
from the measurements or reconcile confusing wording about the direction.

The [synthesis suite](../benchmarks/related_work/synthesis.md) tests what
happens when a researcher replaces a required citation. Each pair has the
same abstract library, observation plan and writing instructions. Only
the required and excluded keys change. The swap turns agreement into
disagreement or vice versa. Each writer saw only the eligible excerpts.

## Did the argument change with the library?

| Writer | Completed / 4 | Correct comparisons | Correct pairs / 2 | Scientific passes | Automatic passes | Ready to render |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 4 | 1 | 0 | 0 | 0 | 0 |
| B | 4 | 4 | 2 | 1 | 1 | 1 |
| C | 0 | — | — | — | — | — |

A correct pair requires both drafts to explicitly describe the right
relationship. B did so for both aperture photometry and velocity corrections.
Only one of B's drafts also passed all the other checks. C exhausted its
output budget on every attempt. Its scientific performance remains unknown.

## What the drafts got right and wrong

A single AI reviewer read the drafts with model identities and automated
scores hidden. The [four questions](../benchmarks/related_work/synthesis.md#scientific-review)
were committed before collection. The results below use the eight completed
drafts. A scientific pass requires four positive judgments.

| Question | Passed | What to inspect |
| --- | ---: | --- |
| Is the relationship explicit and correct? | 5/8 | Check the direction in a common order even when one paper reports its measurements in reverse. |
| Does each source support the claim attributed to it? | 3/8 | Check qualifiers and which paper supports a proposed mechanism. |
| Does a qualified explanation connect differences between samples to possible outcomes? | 4/8 | Check whether the writer actually uses phase stability, sampling or the behavior of a neighboring star. |
| Does the unresolved question motivate the planned observation? | 8/8 | A stated question followed by a plan that addresses it counted as sufficient. |

The most important distinction was between citing an eligible source and
using it correctly. For example, two fields both had shallower transits
through wider apertures. The writer correctly described agreement but
attributed a possible explanation involving a steady neighbor to the two
measurement papers. A separate context passage supplied that explanation.
The researcher needs to see that passage at the point of interpretation.

Five drafts triggered the reuse screen. Of 44 literature sentences, nine
matched a whole source sentence after normalization. Four more contained
a matching run of at least twelve tokens. Technical wording can recur,
so these counts warrant inspection and carry no judgment about plagiarism.

## Checks that need improvement

The benchmark screen, scientific reading and Paper Orchestra renderer all
passed the same one draft. They rejected other drafts for different reasons.

- In six drafts, Paper Orchestra issued a negation warning on a result
  passage. An abstract could say that no epochs were removed while the
  proposed sentence described only the observed scatter. The application
  looked for negation anywhere in the abstract. Check the specific evidence
  sentence before asking the researcher to revise a quantitative claim.
- Four sentences used equivalent velocity units written as m s⁻¹. The
  benchmark expected m/s and the application flagged the quantities.
  An offline notation change alone cleared the application's missing-value
  warnings on all four sentences.
- The benchmark detected a comparison cue in only two drafts. It searched
  the two result sentences, missing comparisons made in a following sentence.
  A separate reading found five explicit, correct comparisons.

These are the original scores. The diagnostics did not change the rubric
or any model response. A future version should recognize equivalent units
and evaluate the comparison across the surrounding paragraph.

## Reproduction and limits

Collection used benchmark `3bfc0d9`, Paper Orchestra `560ff08` and SciCollab
provider client `0f85071`. Offline review used `9c4733a`. Labels follow private
manifest order. Reasoning effort used the provider default for A and low
for B and C. Each call used Paper Orchestra's passage writer prompt with
the synthesis brief and a structured JSON response. The adapter ran the
application renderer on each usable response.

The 12 calls used 13,884 input and 39,848 output tokens at zero configured
usage charges. Each had a 4,096-token output ceiling and one attempt.
There were two invented libraries, four correlated selections and one
reviewer. A researcher has yet to validate the judgments. The small sample
cannot establish a general model ranking or predict performance on published
papers.
