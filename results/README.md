# Outline experiments · December 2026

The [case-level CSV](outline-2026-12.csv) summarizes **870 distinct outline
attempts** from the archived suites. Counts were recomputed offline from
saved manifests and terminal records using the imported rubrics. Aggregate
counts can differ from earlier reports produced with earlier scoring rules.
The archive excludes extraction controls, preliminary connectivity probes
and duplicate uses of the same run in paired comparisons.

| Experiment | Setting | Attempts | Outlines produced | Full passes |
| --- | --- | ---: | ---: | ---: |
| Output budget | 8,192 | 56 | 4 | 3 |
| Output budget | 16,384 | 56 | 10 | 3 |
| Output budget | 32,768 | 56 | 4 | 1 |
| Reasoning effort | Omitted | 56 | 3 | 0 |
| Reasoning effort | None | 32 | 13 | 1 |
| Reasoning effort | Minimal | 56 | 8 | 0 |
| Reasoning effort | Low | 56 | 13 | 2 |
| Staging pilot | V3 | 56 | 24 | 24 |
| External pilot | V2 | 32 | 25 | 23 |
| External pilot | V3 | 32 | 4 | 4 |
| Short workflow | V2 | 104 | 50 | 22 |
| Short workflow | V3 | 104 | 49 | 48 |
| Short workflow | V3.1 | 104 | 91 | 89 |
| Extended workflow | V3.1 | 65 | 50 | 35 |
| Extended recheck | V3.1 | 5 | 2 | 2 |

## Reading the results

A produced outline passed the application checks. A full pass also satisfied
the benchmark rubric. The CSV separates length stops, validation failures
and other failures such as service errors. A failed request has no scientific
grade. For scientific quality, divide passes by produced outlines. For
workflow yield, divide passes by attempts.

- Larger output ceilings alone did not increase full passes. The reasoning
  experiment used unequal model coverage because some settings were unavailable.
- V2 used one generation call. V3 separated evidence placement and literature
  planning and assembled source text locally. V3.1 revised prompts and
  validation and assembled the research overview locally. The matched short
  comparison used 13 models and eight trials per model. This measures the
  workflow, including deterministic processing.
- The extended experiment used five trials per model, with four scientific
  scenarios and a paired metadata change. Seven of 50 outlines missed a
  specific metadata question and six misplaced figures. Some passing
  outlines repeated questions or assumed an unsupported target class.
- Five primary requests received HTTP 503. The separate recheck is retained
  so that recovery does not overwrite the original observations.

The experiments used different research tasks, prompts, model selections
and operating conditions. Pooling them into a single accuracy score would
obscure those differences. The CSV permits count comparisons. Independent
regrading of the historical model outputs requires the private records.
The included synthetic examples exercise the same checks without disclosing
those records.
