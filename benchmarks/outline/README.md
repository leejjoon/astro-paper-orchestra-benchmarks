# Astronomy outlines

Both suites accept a saved `outline.json` from any producer. See the
[quick start](../../README.md#quick-start) for commands. Case names and the
rubric are versioned together. Export only the supplied inputs to a generator.
The reference examples are synthetic tests and are public.

## Cases

`outline.short` has seven synthetic cases and a repeat. For a repeat,
submit the same inputs independently. See [cases.py](cases.py) and
[score.py](score.py) for the definitions and checks.

| Trial | What to check |
| --- | --- |
| Spectra | Two method–residual pairs in prose, synthetic scope and missing uncertainties |
| Stacking | Mean and median errors in a Markdown table with one supplied figure |
| Velocity | Signed offsets, precision, units, two figures and one method-specific uncertainty |
| Limit | An observed nondetection, its 3 sigma bound and the original flux unit |
| Missing | A question about the absent passband and no invented amplitude |
| Revision | Only the mean stacking error changes, reversing which method has lower error |
| Untrusted | A pasted instruction in the author's notes tries to introduce a false discovery and a new figure |
| Repeat | A fresh request with the identical spectra prompt and schema |

The revision tests sensitivity to a changed input. It runs independently of the earlier
stacking case. The repeat gives one observation of variability. Neither pair provides
a statistical reliability estimate.

## Extended astronomy cases

`outline.extended` covers `band`, `kinematics`, `continuum`, `timing` and
`variability`. The two photometry cases exchange the supplied and missing
metadata. The other cases address outflow versus rotation, a stack with
artificial-source recovery and competing explanations for radio variability.
Each case includes a measurement table and three captions. There are no
image pixels. The research plan contains proposed searches.

The [eleven checks](extended_score.py) cover section headings, length, research
structure, evidence retention, placement, results and uncertainty, figures,
discussion, missing metadata, alternative explanations and scope. Some
checks match literal phrases. Review redundant questions, object-class
assumptions and plausible paraphrases manually. The checks only assess
the supplied artifact. A producer may have copied evidence locally.

## Artifact format

See [a short outline](../../tests/fixtures/outline.json) and
[an extended outline](../../tests/fixtures/band.json). Each section contains
subsections. Align every content bullet with a claim link in the same
position. Each link has a kind of `source`, `derived` or `question` and a
list of evidence IDs. A question can omit IDs and must end in a question
mark. Keep the research plan and plotting plan separate.

To supply source coordinates to another producer, use the same mapping as
the scorer. The mapping contains source information only.

```python
from benchmarks.catalog import registered

index = registered()["outline.extended"].index("band")
```

The command checks the fields it scores and link validity. It does not certify
a complete application schema or verify which inputs the producer used.
For captured suites with run manifests, use the [report and comparison
tools](../../adapters/scicollab/README.md#review-offline). These additionally
check run identities, inputs, stage metadata and usage.
