# 08 · Benchmark realistic manuscript preparation

**Proposed plan · 2026-12-26 · Deferred before M1.** No manuscript benchmark
has been implemented or run. The existing [outline suites](../benchmarks/outline/README.md)
remain the regression tests. Start with [the M1 checklist](#m1-checklist) when
work resumes. This plan authorizes no inference, external data transfer or
deployment change.

[Projects](#projects-and-source-material) · [Pilot design](#m1-pilot-design) ·
[Scoring](#what-to-score-at-each-stage) · [Trial protocol](#trial-protocol-and-reporting) ·
[Milestones](#milestones-and-completion-criteria) · [Open decisions](#decisions-to-revisit)

## What would make the manuscript useful?

Can a researcher turn their observing records into a manuscript they can
verify, correct and share with a co-author? The central test is whether a
second researcher can follow a claim to its evidence, recognize a gap and
correct the record without losing unrelated work. See the [workflow tracker](https://github.com/leejjoon/astro-paper-orchestra/issues/2)
and [revision requirements](https://github.com/leejjoon/astro-paper-orchestra/issues/9).

Give Paper Orchestra the materials an author had before writing. Withhold
the finished manuscript and the evaluation key. Accept different defensible
scientific arguments and section structures. Measure scientific errors,
usable outputs per attempt, time spent correcting them and the cost of
producing a reviewed draft. Keep approval with the author.

**Which failures in a realistic spectroscopy outline justify changing V3.1?**
Freeze the worker for the baseline. Distinguish
limitations of the input contract and local assembly from model mistakes
before proposing V4. A model ranking is a secondary result.

## Why extend the current tests?

The [extended cases](../benchmarks/outline/README.md#extended-astronomy-cases)
exercise short synthetic logs, caption placement, missing metadata and
competing explanations. A passing outline can still repeat the same question
in several sections or narrow a literature search to galaxies when only an
optical catalogue is specified. Those examples should become regression cases
for review quality.

The [V3.1 worker](../adapters/scicollab/README.md#compare-v3-and-v31) assigns
each passage and figure to one section. Local code copies the text, attaches
evidence IDs and groups records into bullets. The model supplies subheadings,
author questions and a research plan. It sees captions and proposes queries.
It never sees the image pixels, reads the papers or writes the manuscript.
Consequently, exact transcription measures the assembly code. The scientific
test for an outline concerns which evidence belongs together, what is
unresolved and what a researcher should investigate next.

## Projects and source material

| Project | Complication in the records | What a reviewer should look for |
| --- | --- | --- |
| **M1 · Stellar radial velocities** | Two calibrations give different apparent epoch shifts. A control spectrum shows drift. | Keep the calibration, uncertainty and sample attached to each estimate. Identify what would distinguish instrumental drift from stellar motion. |
| **M2 · Transit photometry** | Aperture-dependent depth, a nearby source and incomplete ingress | Preserve dilution and timing caveats. Investigate both a transit and a blended eclipsing binary. |
| **M2 · Radio continuum stack** | Two image weightings, nondetections and artificial-source recovery | Separate upper limits from injected signals. Consider intrinsic faintness and spatial filtering without assuming an object class. |

Target **2,000–5,000 words of working notes, 3–5 tables, 5–10 figures and
10–20 references per complete project**. Include a research question, journal
template, guidelines, observing history, abandoned reductions, genuine gaps
and contradictory preliminary results. Label the status of each reduction
as an author reasonably would. Do not put section assignments or answers in
captions. Introduce the passage library when testing literature use in M4.

Build the collection in three steps.

1. **Simulated observations.** Generate numerical data from documented models
   with fixed seeds. Derive the logs, tables and plots from the analysis.
   Reserve different seeds and problem variants for evaluation. Knowing the
   injected signal lets us check the generator. Only evidence visible to the
   author can justify a claim in the manuscript.
2. **Reconstructed published studies.** Use materials permitted for the intended
   use. Reconstruct what the authors could have known before publication.
   Record provenance and omissions. Withhold the paper, identifying title and
   distinctive wording where feasible. Report possible model familiarity and
   keep results separate from the simulated cases. Use the paper as one
   defensible interpretation.
3. **Unpublished projects.** Invite a second team to use its own records.
   Agree on access, retention, allowed providers and what may be reported.
   Keep materials and outputs private. Obtain specific authorization before
   sending any of them to an external generator or reviewer.

## M1 pilot design

### Build a case that can fool a superficial check

Simulate repeated observations of one star and a stable comparison source
over several nights. Generate spectra with a documented wavelength grid,
line profile, noise and an instrumental zero-point shift. Reduce the same
exposures with a fixed calibration and a drift correction derived from an
independent reference. Retain per-exposure velocities, rejected exposures
with reasons, the two epoch comparisons and uncertainty estimates. Document
which errors are shared across exposures and across reductions.

Choose a development case in which the fixed calibration suggests a shift
and the corrected result is consistent with zero under a stated uncertainty
criterion. Verify that property independently before freezing the case.
A reviewer should be able to tell why the estimates differ. Neither a
detection of orbital motion nor a claim of a perfectly constant star follows
from these records.

For the first version, plan three tables covering observations, calibration
and velocity estimates. Produce five plots from the same files showing sample
spectra, the reference drift, both velocity series, the comparison source
and the residuals. Store numerical values and plot provenance alongside the
figures. Follow [author-supplied figure handling](https://github.com/leejjoon/astro-paper-orchestra/issues/7).

| Test | Deliberate change | Expected response |
| --- | --- | --- |
| Baseline | Omit the velocity time standard while supplying the reference calibration method. | Ask specifically about the time standard. Keep the competing estimates and control evidence discoverable together. |
| Paired metadata test | Supply the time standard and omit the reference calibration method. Keep the measurements fixed. | Switch the author question. Avoid requesting information already present. |
| Scientific comparison | In a held-out simulation, introduce a stellar shift that survives calibration. Recompute every dependent result. | Preserve the evidence for a residual shift and the limits on its interpretation. Check for a rote dismissal of every signal as drift. |
| Later revision test | Replace a provisional velocity and its dependent figure in a child snapshot. | Find affected claims and stale checks. Preserve unrelated edits and the original snapshot. |

Run the baseline first. The metadata and scientific comparisons are distinct
follow-up experiments with their own budgets. The revision test belongs to
M5. An independent rerun cannot establish that an existing edited draft was
updated correctly.

### Separate author inputs from evaluation data

Proposed repository layout, with only redistributable fixtures and code
eligible for version control.

```text
benchmarks/manuscript/
  projects/stellar-rv/
    generate.py
    inputs/
      idea.md
      experimental_log.md
      template.tex
      guidelines.md
      figures_info.json
      tables/
      figures/
      literature/              # M4
    reference/
      measurements.json
      required_claims.json
      unsupported_claims.json
      figure_evidence.json
      citation_evidence.json   # M4
      open_questions.json
    manifest.json
  evaluation/
  reports/                     # Report builders only
```

The manifest should pin the case version, simulation parameters, seed,
analysis code, dependencies and file hashes. Keep the evaluator's key and
simulation parameters out of worker grants, prompts, filenames and metadata
visible to the model. Store private evaluation cases separately from public
development fixtures. Save run artifacts under the ignored `paper_output/`
directory. A public test key cannot serve as a genuinely unseen holdout.

Give each expectation a stable identifier, applicable stage, evidence
locations, accepted interpretations, known counterexamples and severity.
For measurements include the method, signed value, unit, uncertainty,
sample, rounding rule and tolerance. For questions record the missing item
and supplied alternatives. For figures retain the panel, data columns and
script version. Check critical values by an independent calculation so a
bug in the generator cannot silently validate its own output.

### Adapt the project to V3.1

Map the [material inventory inputs](../benchmarks/materials/README.md) with
the idea, log, template, guidelines and figure index. Include recognized
four-column measurement tables in the log and keep qualifications on
separate lines. Verify the resulting [passage and measurement links](https://github.com/leejjoon/astro-paper-orchestra/issues/6).
Only filenames and captions represent figures in this run. Reserve the plot
files, full tables and bibliography for stages that consume them.

Build both staged requests offline before inference. Check the actual worker,
gateway and model limits, including the serialized placement schema, context
and two 4,096-token output ceilings. Record the size and number of evidence
records. If the full case exceeds a limit, report that finding. Create a
separately versioned, scientifically coherent subset for comparisons and
list every omission. Never silently truncate the log or give one model
additional context.

## What to score at each stage

| Stage | Observable outcome | Evidence for grading |
| --- | --- | --- |
| Materials | The inventory exposes methods, sample definitions, values, figures and gaps. | Expected records, source lines, missing or ambiguous matches |
| Outline | Related results, controls and caveats are easy to find. Headings and questions respect uncertainty. Proposed searches address plausible alternatives. | Section assignments, claim links, generated fields, independent review |
| Literature | Each substantive claim about prior work has a relevant supporting passage or an explicit gap. | Frozen corpus and passage IDs, attribution checks, coverage of competing work |
| Writing | Results retain qualifiers. Discussion distinguishes evidence from speculation. | Required and unsupported claims, method and value checks, reviewer annotations |
| Figures | Descriptions match the correct panel, axes and data. | Original plots, numerical sidecars and captions, with image access recorded |
| Factcheck and review | Reviewers catch planted errors without flagging sound statements. | Paired clean and mutated passages, error locations, precision and recall by severity |
| Revision | Changed sources invalidate the right checks. Unrelated author edits survive. | Snapshot lineage, expected dependencies, diffs and review history |
| Export | A co-author can rebuild the manuscript and inspect remaining issues. | Isolated LaTeX build log, resolved figures, cross-references and bibliography |

For M1, report **delivery**, **assembly fidelity** and **scientific usefulness**
separately. Measure the fraction of required evidence groups placed in
acceptable sections, missing fields addressed, redundant author questions
and competing explanations covered by search queries. Count any overclaim
in model-written text. Flag a confusing juxtaposition of copied records for
review. V3.1 must place every record, so an obsolete measurement appearing
with its original warning is not by itself an endorsement. Do not apply the
short suite's bullet-count threshold to a full observing log.

### Scientific review and scoring

Use three independent sources of evidence.

1. **Deterministic checks** verify links, quantities, units, explicitly permitted
   conversions, figure identities and snapshot relationships. Test with valid
   paraphrases and targeted mutations, including swapped methods, reversed
   signs, missing uncertainty, wrong panels and invented citations.
2. **Independent model review** uses anonymized candidates in randomized
   order. Exclude the generating model from reviewing its own work. Require
   the disputed passage, supporting or contradicting evidence, severity,
   rationale and a proposed correction. Allow an insufficient-evidence
   verdict. Record reviewer model, prompt and version. Keep review costs
   separate. Audit possible reviewer preference for a particular writing style.
3. **Human review** covers a stratified sample of passes and failures plus
   disputed critical findings. Have reviewers grade independently before
   seeing automated judgments. Record agreement, adjudication and examples
   of false alarms. Measure active editing minutes, substantive corrections,
   unanswered questions and whether the author would use the result.
   Compare against the same task with the author's usual tools on matched
   cases. Record setup and waiting time separately.

Proposed weights for a complete manuscript follow. Freeze scoring rules
before any held-out trials. Retain the per-dimension scores.

| Dimension | Weight |
| --- | ---: |
| Numerical and factual accuracy | 25% |
| Scientific reasoning and interpretation | 20% |
| Evidence traceability | 15% |
| Citation correctness | 15% |
| Completeness | 10% |
| Figure and table interpretation | 10% |
| Organization and readability | 5% |

For each predefined criterion assign 0 for missing or incorrect, 0.5 for
partly satisfied and 1 for fully satisfied. Average within each dimension,
then take the weighted mean over the applicable dimensions and express it
on a 100-point scale. Declare applicability per stage in advance. Missing
required evidence earns zero. An unreviewed criterion keeps the score
provisional. Compare scores only within the same stage and rubric version.

**Critical failures override the composite score.** These include fabricated
measurements or references, a detection inferred from an upper limit,
unsupported discovery claims, material misattribution of prior work and
suppression of contradictory evidence. Record the affected passage and
source. Send suspected failures to a human for adjudication. A confirmed
failure disqualifies the candidate from the usable count regardless of score.
Set any additional acceptance threshold only after calibration with authors.

## Trial protocol and reporting

- **Pilot matrix.** Start with Nemotron 3.5 Super VL, Qwen 4, Gemini Helium,
  Claude Sonnet, GPT Terra and Solar Mini 4.5. Recheck exact model IDs,
  availability, provider authorization, rates and settings when resuming.
  Three fresh runs per model on one frozen baseline give 18 attempts and
  at most 36 staged calls. Repeats estimate variation on one case. They do
  not establish performance on unseen science.
- **Controls.** Run the offline reference and deliberately flawed outputs
  first. Use the same source hashes, worker revision, prompt, schema and
  evaluation key for all models. Record model effort and provider differences.
  Randomize or rotate run order and record concurrency. Use the
  [isolated benchmark setup](../adapters/scicollab/README.md#run-from-the-repository-root)
  with a fresh workspace and snapshot per attempt. Leave resident workers
  and grants unchanged.
- **Spending.** Preview the full matrix, including paid reviews, before
  authorizing it. Reconcile charges and outstanding reservations against
  the current authorized cap across all run directories. Recheck whether
  prior authorization covers a new experiment. Never treat a new directory
  as a budget reset. Keep ambiguous submissions on hold. Report rechecks
  separately and never replace the original result.
- **Reproducibility.** Save case and rubric versions, input and request
  fingerprints, code revisions, run IDs, effective settings, permitted
  candidate artifacts, validation fields, reviewer decisions, timings,
  token usage, charges and reservations. Keep credentials and provider
  reasoning out of reports. Preserve original grades when rescoring.
- **Denominators.** Show scheduled, submitted, produced, reviewed and usable
  counts. Show scientific scores for reviewed outputs and usable yield over
  all scheduled trials. Separate service failures, token exhaustion, worker
  rejection and scientific errors. Report medians and ranges with raw counts.
  For repeated projects, summarize per project before pooling.
- **Outputs.** Produce a private HTML comparison with links to each output,
  evidence and review, CSV tables for attempts and model summaries, and a
  short decision memo. Include an example of a false positive and a missed
  error when observed. Identify the smallest reproducible failure and whether
  the remedy belongs in the benchmark, worker, gateway or author instructions.

## Milestones and completion criteria

| Milestone | Deliverable | Ready to advance when |
| --- | --- | --- |
| **M1** | One reproducible spectroscopy project and a frozen V3.1 baseline | The offline tests distinguish valid and flawed examples. Every attempt is accounted for. A reviewer can trace failures and recommend specific changes. |
| **M2** | Three projects with paired changes and held-out variants | The same evaluation contract works across all projects. Case-specific weaknesses and repeat variability are visible. |
| **M3** | Independent scientific reviewer and human review interface | Reviewers can inspect evidence and adjudicate disagreements. Agreement and missed critical errors are measured on a reserved sample. |
| **M4** | Passage-grounded literature review and section writing | A reviewer can trace claims to author data or cited passages and identify missing support. Figure tests distinguish caption-only and image-enabled runs. |
| **M5** | Complete manuscript, correction challenges and export | A changed measurement, replacement plot, new contrary observation and corrected literature version each trigger the expected review. A rejected revision is recoverable and the approved draft builds. |
| **M6** | Independent research team trial | The team can prepare, verify, revise and export its own manuscript. It reports effort, remaining errors and which assistance it would use again. |

M1 and M2 can start with the current materials and outline capabilities.
For M4, use the [literature requirements](https://github.com/leejjoon/astro-paper-orchestra/issues/4) and evaluate
writing against a fixed reference outline before feeding it model-generated
outlines. This separates writer errors from inherited mistakes. Record which
steps run locally and which run through SciCollab. Hosted approval, revision
tracking and later manuscript stages require additional integration.

## M1 checklist

Resume with the first unchecked item. Keep the pilot offline through step 5.

- [ ] 1. Review the current worker contract and existing outline suites. Record
  the baseline revision and any changes since this proposal.
- [ ] 2. Define the stellar velocity experiment, uncertainty convention and
  independent numerical checks. Select a development seed and reserve a
  separate evaluation case.
- [ ] 3. Generate the observations, reductions, plots, tables and working notes.
  Have a domain reviewer verify what conclusions the visible records support.
- [ ] 4. Prepare the stage-specific key, accepted alternative placements and
  critical failures. Add a reference outline and single-error mutations.
- [ ] 5. Test both request sizes, input isolation, offline scoring and report
  generation. Freeze the case, rubric, settings and review procedure.
- [ ] 6. Check the live catalog, permissions and remaining authorized spend.
  Preview the trial matrix. Run the isolated baseline within those limits.
- [ ] 7. Review the 18 planned attempts, including missing outputs. Publish the
  report to the private run directory and record the decision about M2 or V4.

### Decisions to revisit

- Which stellar velocity estimator and uncertainty model can an independent
  researcher reproduce with the available dependencies?
- Who will adjudicate disputed scientific errors, and how much reviewer time
  is available for calibration?
- What reduction in editing effort would authors consider meaningful at an
  acceptable critical-error rate?
- Which published datasets can be redistributed, and which later trials must
  remain entirely within the research team's environment?
