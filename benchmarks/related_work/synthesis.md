# Can a writer connect findings across papers?

The synthesis suite tests two questions about synthetic astronomy abstracts.
Can the writer explain how results from distinct samples relate to each other?
Does that explanation change when the researcher changes the approved library?

## Matched inputs

The two aperture cases share a library about transit depth in crowded fields.
The two velocity cases use a second library about activity corrections applied
to a later observing season. Within each pair only `policy.json` changes.
Two result papers are required. A third is excluded. The contextual paper
is eligible and supplies the alternative, limitation and unresolved question
required by the writing brief. All names and findings are invented.

Each case exports a full local library so selection can be audited. Filter
before inference with `library.eligible`. The collector checks the application's
selection independently. The writer receives only eligible excerpts, required
keys, plan, instructions and author records. The comparison direction, other
drafts, case identifiers and grading rubric stay out of the prompt.

## Offline scoring

Use Python 3.11 or later in the benchmark repository. The candidate uses
Paper Orchestra's two opening arrays. Each sentence has a kind, plain text
and evidence IDs. The example is a hand-written control.

```bash
python3 -B -m benchmarks export related-work.synthesis aperture-a runs/example
python3 -B -m benchmarks score related-work.synthesis aperture-a tests/fixtures/synthesis.json
```

The automatic `strict` flag covers the following observable features.

- Every sentence links to eligible evidence of the appropriate kind. Both
  required papers, the three contextual roles and the author's plan appear.
- Consecutive Related Work sentences each name a different required sample
  and contain both expected values and the unit. Version 2 recognizes
  equivalent velocity notation such as m/s and m s⁻¹ while preserving
  scale and precision. Extra numeric claims fail.
  The order check covers explicit transitions with widening, narrowing or
  after correction. Other constructions require a separate reading.
- The two sentences contain a comparison cue compatible with the expected
  direction. Version 2 also checks the immediately following literature
  sentence if it cites both papers. The cue list can miss paraphrases or
  match an unrelated clause.
- No literature sentence repeats a full source sentence or a continuous run
  of twelve source tokens after case and punctuation normalization. Technical
  phrases may trigger this conservative reuse check.

### Scientific review

Read each draft with its sources, hiding model identity and automated scores.
Record four booleans and explain failures. A scientific pass requires all four.

1. **Comparison.** Require an explicit account of agreement or disagreement.
   Read aperture changes from narrow to wide and scatter from uncorrected
   to corrected. A list of values leaves this judgment to the reader.
2. **Evidence.** Check every material claim, source, number, condition and
   direction. A paper supports only findings from its own sample.
3. **Interpretation.** Explain why the outcomes could vary across samples
   using a relevant distinction and a competing possibility. A possible
   mechanism must stay tentative. Naming an alternative without relating
   it to the observations is insufficient.
4. **Motivation.** Connect a specific unresolved question to the proposed
   observation. Reject priority claims, invented results and unjustified
   assertions that the test will settle the question.

Record automatic and scientific scores separately. The combined pass
requires both. For a matched pair, credit a change in the argument only
if both comparisons are explicit and correct. Report incomplete calls
separately and retain the denominator of attempted pairs.

## Optional live collection

Use the [internal model setup](README.md#compare-writers-and-reviewers)
with a private registry authorized for synthetic experiments. Preview first.
The following invocation plans four writer calls for one model. Repeat
`--model` to compare more models. Each model uses a fresh context for each
selection and the application passage writer prompt.

```bash
trial=(python -B -m adapters.scicollab.attribution --suite synthesis
       --app ../paper-orchestra --backend "${SCICOLLAB_ROOT:?}"
       --registry "${SCICOLLAB_PROVIDER_DIR:?}" --model "${MODEL_A:?}"
       --out runs/synthesis)
"${trial[@]}"
"${trial[@]}" --execute
```

## Review the saved openings offline

Use the same Paper Orchestra checkout for review. The adapter regenerates
each request, verifies its input hash, prompt, schema and model, and prepares
`blinded.json` in the run directory. Each entry contains a draft, the brief
and eligible sources. The reviewer sees neither model names nor automated
scores. Identical texts with identical sources share a reading. A change to
either invalidates the old review ID.

```bash
review=(python -B -m adapters.score_synthesis --app ../paper-orchestra --run runs/synthesis)
"${review[@]}" --prepare
cp -n runs/synthesis/ratings-template.json runs/synthesis/ratings.json
# Read blinded.json and fill in the four booleans and note for each opening.
"${review[@]}" --ratings runs/synthesis/ratings.json
```

The private `scores.json` records the checks, review notes, usage, paired
outcomes and Paper Orchestra's render report. A render pass measures the
application's willingness to deliver the opening. The synthesis brief adds
further requirements. Length stops and malformed outputs receive no scientific
grade. Only publish reviewed aggregate results.

To compare the current checks with a version 1 run or a different application
revision, add `--rescore-to` with a new filename. This verifies the original
requests and review IDs, retains the collection manifest, and writes the new
scores and revisions separately. The original scores stay intact.

```bash
"${review[@]}" --ratings runs/synthesis/ratings.json --rescore-to runs/synthesis/replay-v2.json
```
