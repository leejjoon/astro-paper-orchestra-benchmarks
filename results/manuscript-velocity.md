# Two-night velocity pilot · 1 January 2027

The original v1 run passed **29 of 29** checks. A fresh v2 run at
`8aea935` against application `3950198` also passed **29 of 29**, including
the stricter decision and rendered attribution checks. Both runs used
the same scientific case. The measurements and timing below describe
the original v1 run.

A clean second build reproduced the extracted paper text and evidence trace.
The scripted repair preserved the approved wording and rejected spacing
edit in this example. An independent human reading remains open.

## What changed

Exposures are paired across two nights. After the author approved the
first draft, we corrected the second-night value for T2 from 6.11 to
6.51 m/s. Averaging the four target pairs changes the mean by 0.10 m/s.
The comparison stayed fixed. All errors below are standard errors in m/s.

| Estimate | Approved | Revised |
| --- | ---: | ---: |
| Fixed calibration, target | +7.30 ± 0.20 | +7.40 ± 0.20 |
| Fixed calibration, comparison | +7.50 ± 0.20 | +7.50 ± 0.20 |
| Target minus comparison | −0.20 ± 0.28 | −0.10 ± 0.28 |

The corrected shift remains consistent with zero. Subtracting a stable
comparison could remove common drift. The observations cannot establish
that stability or rule out stellar variability.

## Completion and effort

| Measure | Observed |
| --- | --- |
| Application commands | 24 successful, 1 expected refusal to apply the stale review, 0 unexpected exits |
| Author decisions | First round accepted one wording edit and rejected one formatting edit. Second round accepted six dependent edits. |
| Changed lines | Two prose estimates, two table rows and their two evidence IDs. The approved wording and original spacing survived. |
| Recovery | The first round remained intact. The benchmark restored all 16 files from its archive byte for byte, including the earlier PDF. |
| Rebuild | Two citation keys resolved, one two-panel plot, one table, zero unresolved references. |
| Effort | Scripted choices and relinking. No human time measurement. The 25 application commands took 11.5 seconds combined, excluding plotting, archiving and the separate build. |
| Model usage | The commands used scripted inputs and local literature. The runner did not meter requests or charges. |

A second invocation used just the benchmark source archive and the copied
handoff in a fresh directory on the same machine. The two rebuild reports
matched exactly. The corrected row in Table 1 leads to `m-3c64d93ba0c3`,
line 17 of sources/log.md and the two means computed from the exposure
sheet and correction. The reader script reused the producer’s reduction
routine for this one row. The scorer separately compared all estimates
against a fixed answer key. Visual inspection of the rendered plot showed
the revised values, the uncertainty bars and zero within the corrected
interval. The automated figure checks used file hashes and panel data.

## Scientific errors and review gaps

- The stale draft had four outdated estimates, on TeX lines 42, 44, 55
  and 59. All four were flagged. Two warnings incorrectly described the
  stale −0.20 m/s estimate as an uncertainty mismatch. Its uncertainty
  remained 0.28 m/s. The location check passes despite the misleading reason.
- The outline had 12 warnings after the correction. Relinking left one
  warning for the abstract, supplied separately in the template.
- The approved and revised drafts had zero measurement or figure warnings.
  Both still had three citation occurrences requiring full-text checks.
  The two synthetic bibliography entries lack journal fields. The PDF
  resolves them, but the entries are incomplete.
- The text calls the comparison stable while the author still asks whether
  that assumption holds across the two nights. The question survived the
  handoff. A reviewer should qualify that sentence or supply evidence.

**Recommendation.** Repeat with a second researcher before expanding to
transit photometry or radio continuum. Ask them to reconstruct the claim,
report the remaining assumptions and record their own editing time. Fix
the misleading warning and test whether an unsupported stability assumption
is visible in the paper as well as the decision record.

## Reproduction

Follow the [producer and reader guide](../benchmarks/manuscript/README.md)
with suite `manuscript.velocity` v1, case `correction`, seed 47219,
benchmark commit `9351042` and [application commit 5a3f727](https://github.com/leejjoon/astro-paper-orchestra/commit/5a3f727f09e9e63d7b73578615ee22b51302db53).
Both working trees were clean. The canonical input SHA-256 was
`6465e12af93b010374fdea8dd9ab5c3fcff62d8234f5b53d049a889a4fae3d5a`.
The v1 run used Python 3.11.18, Matplotlib 3.11.2, TeX Live 2026,
BibTeX 0.99e and Poppler 26.08.0. The outline, local literature, scripted
findings and repair rules were fixed. A development rehearsal and the
extra build are excluded from the case count. This single public case
cannot measure model quality or generalization.
