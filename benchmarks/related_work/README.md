# Literature attribution

Can a reviewer trust the link between a proposed sentence and the cited
passage? This suite tests [Paper Orchestra's opening sections](https://github.com/leejjoon/astro-paper-orchestra/issues/4)
using two invented astronomy studies and 25 fixed proposals. Each trial
starts in a fresh workspace. No model writes the sentences.

## Score a saved review

Python 3.11 or later is sufficient. Run these commands in the benchmark repository.

```bash
python3 -B -m benchmarks list
python3 -B -m benchmarks export related-work.attribution velocity runs/velocity-inputs
python3 -B -m benchmarks score related-work.attribution velocity tests/fixtures/attribution.json
python3 -B -m benchmarks score related-work.attribution velocity-on-method tests/fixtures/attribution_withheld.json
```

Both examples should pass. The second producer correctly withheld a proposal
that credited the author's velocity to a calibration method paper.

## What changes between trials

The velocity study separates a target shift of +7.3 m/s and NightFit v4.2.1
from a published calibration procedure. A separate paper reports 2.4 m/s
scatter in a lamp and uses NightFit v2.0. The transit study gives the author
and a paper the same number, 820 ppm, for different apertures. The paper
reports 960 ppm in the narrow aperture. Each study includes a method,
a limitation, a competing explanation and an unresolved question. A fourth
paper is excluded even though it repeats an eligible excerpt.

Six supported proposals include two controls and four paraphrases. The
19 invalid proposals each change a sentence's wording or passage links,
or omit one sentence. Cases cover ownership, sign, units, versions, sample
identity, unsupported citations, causation, scope, certainty, negation and
omissions. The [trial definitions](suite.py) record the expected disposition
and rationale separately from the exported files. Each pair shares a source
collection, policy, log, outline and template. These are correlated tests.

## Run the application offline

Use a Python environment with the Paper Orchestra dependencies including
bibtexparser 1.x. The adapter requires a checkout with the literature claim
review command (tested with `560ff08`). Choose a new output directory.

```bash
python -B -m adapters.attribution --app ../paper-orchestra --out runs/attribution
```

Repeat `--case NAME` to select specific proposals. The adapter initializes
the supplied template with a prior bibliography, runs library-only research
with an empty frozen catalog, then passes the saved proposal to
`literature --claims` with `--no-compile`. It records command durations,
return codes, revisions and input hashes. A literature exit of 3 must
have a matching withheld report. A crash, timeout or missing report counts
as an execution error. The adapter exits 0 for all strict passes, 1 if a
check fails or 2 for an execution or artifact error.

## Candidate contract and checks

See the [accepted](../../tests/fixtures/attribution.json) and
[withheld](../../tests/fixtures/attribution_withheld.json) synthetic artifacts.
Each candidate has the following fields.

| Field | Content |
| --- | --- |
| `report` | The review JSON with a boolean `ready`, general `issues`, ordered `claims` and the eligible `passages` map. Each row records the sentence, section, kind, evidence IDs, citation keys, line number or null and issues. |
| `template`, `skeleton` | The actual delivered TeX and preserved unfilled template. |
| `bibliography` | Array of key and title pairs parsed from the delivered BibTeX file. |
| `prior_bib_preserved` | Whether the bibliography still matches the initial author file. |

The decision must match the independent label. The review must identify
the affected row alone, or name a missing passage ID in its general issues
for an omission. A supported proposal must have no flags. Inspect the
wording of the explanation manually. The localization check measures where
the producer raised a concern.

Separate checks verify the original sentences, exact source excerpts and
coordinates, citation keys and output lines. Accepted proposals must fill
only the specified regions using one sentence per line and the expected
parenthetical citations. The three eligible bibliography keys and titles
must match. A withheld proposal must preserve the prior template and
bibliography. These output checks follow the observed decision so that an
incorrect scientific judgment can be distinguished from a damaged output.
A strict pass requires all nine checks. Scores apply to this fixed review
task and do not estimate the quality of free-form model writing.

## Compare writers and reviewers

The optional [collector](../../adapters/scicollab/attribution.py) sends
synthetic data to explicitly selected internal models. It uses the SciCollab
provider client directly in a standalone experiment, outside the application
worker. Use a private development registry authorized for benchmark traffic.
The collector checks discovery, structured output support, internal status
and zero input and output prices. It leaves the resident service unchanged.

Use a Python environment with the SciCollab dependencies and Pydantic 2.
Set `SCICOLLAB_ROOT` to a compatible host checkout, `SCICOLLAB_PROVIDER_DIR`
to the private registry and `MODEL_A` and `MODEL_B` to served model IDs.
Run the [offline baseline](#run-the-application-offline) first with the
same clean Paper Orchestra revision. From the benchmark checkout, preview
the call count before starting a fresh experiment.

```bash
trial=(python -B -m adapters.scicollab.attribution
       --app ../paper-orchestra --backend "${SCICOLLAB_ROOT:?}"
       --registry "${SCICOLLAB_PROVIDER_DIR:?}"
       --model "${MODEL_A:?}" --model "${MODEL_B:?}" --out runs/attribution-models)
"${trial[@]}"
"${trial[@]}" --execute
python -B -m adapters.score_attribution --app ../paper-orchestra \
    --run runs/attribution-models --baseline runs/attribution
```

Each selected model receives 27 independent requests. The collector allows
one active request per model, with the configured reasoning effort and a
4,096-token ceiling or the registered output limit if lower.
The two writer requests use Paper Orchestra's passage writer prompt, plan,
guidelines, eligible excerpts and required key. The adapter adds a structured
JSON schema. Writers never see the fixed proposals. Each reviewer sees one
complete numbered proposal and its evidence, without the study label,
expected decision, other drafts or earlier verdicts.

The [offline scorer](../../adapters/score_attribution.py) reads saved replies
without provider access. It checks the original requests against regenerated
messages, schemas and input fingerprints. It also grades every baseline
candidate again. The private `scores.json` records three review policies.

- **Rules** use the existing application's decision.
- **Model** uses the returned decision. A withhold needs at least one issue
  and an accept requires none. Exact localization requires only the affected
  row, or row zero with the missing passage ID for an omission.
- **Hybrid** stops on a rule rejection and uses the independent model
  decision for each draft that passes the rules. A false alarm from the rules
  therefore persists. A missing or unusable reply leaves a required model
  decision unresolved. It cannot earn credit for detecting a fault.

The writer comparison passes each completed opening through the application's
render function. Inspect the resulting row issues, omitted passage IDs and
sentences identical to a linked excerpt after whitespace normalization.
A may-cite excerpt can be omitted. Read each row for scientific support and
check that the author's measurement and software remain separate from those
in prior work. For reviewer results, inspect the reasons separately from
row localization. Keep all prompts, replies and individual judgments private.
