# Optional SciCollab adapter for astronomy outlines

This suite exercises the SciCollab outline worker
through the model gateway. It measures how often a request produces a candidate, how
well each candidate preserves the supplied evidence, and where unsuccessful runs stop.
A separate extraction task helps diagnose whether a smaller request works on the same model.

Use the [internal launcher](#run-from-the-repository-root) for zero-price models.
The [BizRouter launcher](#bizrouter-paired-benchmark) has a separate cost preview and paid-run switch.

See the [case descriptions](../../benchmarks/outline/README.md).

## Run from the repository root

This optional launcher needs compatible application and host checkouts. Set
`PAPER_ORCHESTRA_ROOT` to the absolute path of the Astro Paper Orchestra checkout
containing `integrations/scicollab/worker.py`, its connected test helpers and the
staged outline capability. The adapter computes the worker digest from this
checkout. Run commands from the **benchmarks** repository. Set
`SCICOLLAB_ROOT` to the test host checkout. The default offline suite requires
neither checkout.

Use the development K3s setup described in the application's
`integrations/scicollab/README.md`
with a matching SciCollab checkout, SDK and test dependencies. The host must support
streaming, discovery, reasoning effort and first-answer timing. Use a dedicated internal
provider whose entire served catalog is authorized for synthetic testing and carries
zero usage prices. The launcher checks the provider's internal flag and configured
prices. Discovery can also return models with no individual registry entry.
The operator must verify that the same terms apply to those models.

Set `SCICOLLAB_PROVIDER_DIR` to the host's private provider directory and
`SCICOLLAB_PROVIDER_ID` to the selected internal provider ID. The backend reads its
own key files. Keep those files outside this checkout. The worker receives no API key.

First preview the live catalog and planned request count. This step contacts discovery
without submitting any inference. The following examples use Bash.

```bash
backend="${SCICOLLAB_ROOT:?Set the host checkout path}"
out="paper_output/outline-$(date -u +%Y%m%dT%H%M%SZ)"
bench=("$backend/.venv/bin/python" -B -m adapters.scicollab.run
       --backend "$backend" --registry "${SCICOLLAB_PROVIDER_DIR:?}"
       --provider "${SCICOLLAB_PROVIDER_ID:?}"
       --jobs 1 --all-served)
"${bench[@]}" --out "$out"
```

Use `--models NAME1 NAME2` to select a subset in place of `--all-served`. The latter
selects every model advertised by this provider at run time, including newly served
models. The list freezes on the first live run. Increase `--jobs` up to eight if the
test environment has capacity. Each model has at most one active request in this suite.
Parallelism and other provider load can affect latency.

The following commands submit eight outline calls and one optional control per model.
They consume real inference capacity. The control uses the same user message as Spectra
and changes the system instruction and schema to request seven fields. It scores the
two residuals, their measurement IDs, unit, sample size and uncertainty availability
by exact match. It has its own totals.

```bash
"${bench[@]}" --out "$out" --run-internal --with-control
python3 -B -m benchmarks.outline.report "$out"
```

The live fixture runs the host code from the specified checkout using temporary API,
database, artifact and worker test resources. It leaves resident approvals, model aliases
and workspace settings unchanged. Temporal retains test workflow history. Only the
temporary registry exposes the [control worker](control.py). Each call uses streaming,
a 30-second idle limit, a 300-second deadline and by default up to 8,192 output tokens. The temporary
input limit is 131,072. Configured reasoning effort is preserved. Others use the provider
default. Latency and tokenization can differ across models.

If interrupted, use the same command with `--resume` for the full trials. Repeat the
control command for unfinished controls. Both skip any existing submission directory,
including a trial that might have reached the provider. Investigate unresolved runs
using the saved submission and run IDs. Use a new directory for a deliberate rerun.
Settings, discovered models, fixtures, backend Git revision and worker digest must match
the saved suite. For a concurrent control launcher, `--control --wait-seconds 3000`
allows each model to finish its full trials first.

## BizRouter paired benchmark

Use a dedicated temporary provider registry and a host supporting per-capability
approval, streaming, rate limits and charge reservations. Consult the host's
model gateway documentation for registry setup.
In the temporary registry, restrict `bizrouter_hybrid.allow` to the requested models.
Include `sci.paper-orchestra.outline@v2` and `sci.paper-orchestra.outline@v3`
in both `bizrouter_hybrid.additional_capabilities` and the `capabilities` list
of each selected pinned alias. Retain the existing deny list and price limits.
Set `SCICOLLAB_PROVIDER_DIR` to this private directory.
The launcher checks the gateway's catalog for each worker. The isolated fixture
registers its own workers and leaves resident grants unchanged.

The following command requests model metadata only. It prints the selected aliases,
rates, reasoning effort, streaming settings, per-run budget and any blocked approvals.
It sends no prompts and creates no suite.

```bash
backend="${SCICOLLAB_ROOT:?Set the host checkout path}"
registry="${SCICOLLAB_PROVIDER_DIR:?Choose the dedicated benchmark registry}"
biz=("$backend/.venv/bin/python" -B -m adapters.scicollab.bizrouter
     --backend "$backend" --registry "$registry")
"${biz[@]}"
```

The default IDs are `google/gemini-helium`, `openai/gpt-6.1-terra`,
`anthropic/claude-sonnet-5.6` and `upstage/solar-pro4`. To choose a subset or
another approved model, append `--models ID1 ID2` to the Bash array before previewing.
Each model receives all eight synthetic cases on v2 and v3. The default set
covers 64 runs and up to 96 provider calls. The model list stays fixed across
versions. The gateway retains control of model aliases, rates and inference settings.

To preview the six-model comparison including Solar Mini 4.5 and Qwen 4, include
the two additional IDs in the temporary registry allow list, then run the following
before authorizing inference. This selects 96 trials and at most 144 calls.

```bash
biz+=(--models upstage/solar-mini-4-5 bizrouter/qwen4-35b-a3b
      google/gemini-helium openai/gpt-6.1-terra
      anthropic/claude-sonnet-5.6 upstage/solar-pro4)
"${biz[@]}"
```

### Authorize external inference

Only use the following command after reviewing the preview and approving the
external transfer and spending limit. The workers send synthetic research notes,
figure metadata, template information, editorial instructions and structured
output schemas through BizRouter to the selected models. The platform pays.
The gateway reads its existing credential. No supplier key belongs in this repository.

```bash
out="paper_output/bizrouter-$(date -u +%Y%m%dT%H%M%SZ)"
"${biz[@]}" --run-external --out "$out" --max-usd "${APPROVED_USD_LIMIT:?Set the approved total USD limit}"
```

- The limit covers **both versions and all models in this directory**, including
  settled failed attempts and earlier submissions on resume. Only one trial runs
  at a time. Starting a new directory creates an independent budget.
- The gateway reserves the model's full input ceiling plus the requested output
  ceiling at the catalog's token rates. V2 requests 8,192 output tokens once.
  V3 requests up to 4,096 twice. The launcher budgets for both calls up to the
  model's run limit. The gateway settles each call before reserving the next.
- Allow enough headroom for the largest remaining run budget on top of prior
  charges. The sum of all run budgets is a conservative bound. The illustrative
  total assumes 2,000 input and 1,000 output tokens per provider call. Actual
  usage varies. The cap applies to gateway USD token accounting. Provider billing,
  including currency conversion, may differ.
- All selections must be approved before the first paid run. The launcher stops
  on a changed rate, unavailable alias, insufficient remaining budget or uncertain
  dispatch. Review the saved metrics before resuming. Incomplete submissions and
  uncertain charges block ordinary resume. Never delete a submission directory
  or retry a timed-out provider call while its charge is unresolved.
- For a terminal `FAILED` run with gateway state `UNKNOWN` caused by an idle or
  overall deadline, `--resume --hold-timeout RUN_ID` keeps the verified reservation
  against the cap and proceeds only with unsubmitted trials. Repeat the flag for
  each reviewed timeout. The launcher checks the original token rates and charges,
  leaves the timed-out row unchanged and keeps its actual usage unknown. Reconcile
  those calls against provider billing separately.
- To continue after a clean interruption, repeat the paid command with the
  **same** `out`, models, code and settings and add `--resume`. Supply the total
  authorized cap again. The launcher skips submitted trials. If the remaining
  budget is insufficient, a higher total requires fresh approval.

Open `v2/report.html` and `v3/report.html` for per-version reports.
`v3/paired.csv` and `v3/paired-summary.csv` compare the same model and trial
across both versions. The reports show gateway token charges, including charges
for rejected responses. Raw cost fields ending in `Nanos` use billionths of a
US dollar. When streaming is off, first-answer timing reflects receipt of the
whole response. Avoid comparing it to streaming time to first token.

The following tests use a dummy credential and a mock HTTP transport. They
exercise the backend's hybrid approval policy for v2, V3 and V3.1, including a rejected query and a lost second response.

```bash
SCICOLLAB_TEST_K3S=1 PYTHONPATH="$PAPER_ORCHESTRA_ROOT:$backend/tests:$backend/src" \
  "$backend/.venv/bin/python" -B -m pytest -q -p no:cacheprovider \
  -p conftest -p test_k3s_single_task --asyncio-mode=auto \
  -o asyncio_default_fixture_loop_scope=function adapters/scicollab/connected_bizrouter.py
```

## Compare staged outlines

Use `--staged` for outline v3.
Each model receives eight trials with up to two calls each. For a paired comparison
choose matching efforts for both workers. Repeat `--model-effort MODEL EFFORT` for
each override. Unspecified models keep their registry settings. Use `default` to
omit the wire field and `none` to send that explicit value.

```bash
# Use the same bench array, output base and settings for both versions.
settings=(--model-effort "${MODEL_NAME:?}" none)
"${bench[@]}" "${settings[@]}" --out "$out-v2" --run-internal
"${bench[@]}" "${settings[@]}" --out "$out-v3" --staged --run-internal
python3 -B -m benchmarks.outline.report "$out-v3"
python3 -B -m benchmarks.outline.staged "$out-v2" "$out-v3"
```

The last command also accepts a completed v2 effort sweep directory as the first
argument. It selects one v2 observation per model, effort and trial. It checks
backend revision, settings, fixture equality, wire effort and distinct run IDs.
See `paired.csv` and `paired-summary.csv` in the staged output directory.
The workers use different prompts and schemas. V3 assembles evidence locally
and only plans around supplied plots, so the comparison measures the whole
workflow. A higher rubric score alone says little about the prose quality.

Each v3 stage has its own 4,096-token allowance, 30-second idle limit and
300-second overall deadline. Each call can spend part or all of the output
allowance on reasoning. See `stages.csv` for individual call timings, token counts,
reasoning fields and hashes. The run summary uses the body call for first output,
first answer and request hash. Durations and usage sum the attempted calls.
Missing usage leaves the run total unknown. The paired summary sums all known
stage usage. Body and final check failures identify the last completed stage.
Rejected text is discarded, so these labels cannot identify the precise cause.
Use separate v2 runs for extraction controls, effort sweeps and budget ladders.

### Compare V3 and V3.1

Use `--staged-31` to run only V3.1.
It keeps the V3 capability ID and token limits. The new suite records
`staged_version` and checks the revision marker in every published manifest.
The output CSV and HTML show which question fields received punctuation edits.
Failed runs retain only the first validation error and gateway telemetry.

For internal models, reuse the previous Bash arrays and baseline report.

```bash
"${bench[@]}" "${settings[@]}" --out "$out-v31" --staged-31 --run-internal
python3 -B -m benchmarks.outline.report "$out-v31"
python3 -B -m benchmarks.outline.revision --pair "$out-v3" "$out-v31" --out "$out-revisions"
```

For BizRouter, start with the preview below. The paid command uses a fresh
budget directory, so subtract earlier charges and reservations from a shared
cap first. Use the same selected model IDs and order as the V3 baseline.

```bash
"${biz[@]}" --staged-31
# After checking the preview and obtaining authorization for the remaining budget
"${biz[@]}" --staged-31 --run-external --out "$out-v31" --max-usd "${REMAINING_USD_LIMIT:?}"
python3 -B -m benchmarks.outline.revision --pair "$out/v3" "$out-v31/v3" --out "$out-revisions"
```

V3.1 alone runs eight trials per model, up to 16 calls. The BizRouter launcher
uses the `v3/` subdirectory for gateway accounting. The revision comparison
accepts multiple `--pair BASELINE CANDIDATE` arguments. It verifies matching
backend, settings, prices, cases and model lists within each pair, plus distinct
run IDs and changed request fingerprints. Open `index.html` for paired case
links, `models.csv` for totals and `trials.csv` for changes in individual cases.
Keep the original reports in place so the relative links continue to work.

## Extended astronomy cases

Use `--staged-31 --extended` for five [synthetic observing records](../../benchmarks/outline/extended_cases.py)
per model. These replace the eight short trials for this run. Each record has
three figure captions, a measurement table, uncertainties or limits, competing
interpretations and one missing observing parameter. Four scenarios cover
photometric dips, a spectral line wing, a continuum nondetection and radio variability.
The two photometry trials change only which metadata is missing. Check whether
the author question switches from the passband to the timestamp scale.

Keep the internal and paid Bash arrays from the examples above. Use fresh directories.
Each model can make up to ten calls at 4,096 output tokens per call. Preview the
external selection and subtract earlier charges and reservations from the authorized
cap before submitting any paid requests.

```bash
root="paper_output/outline-extended-$(date -u +%Y%m%dT%H%M%SZ)"
"${bench[@]}" "${settings[@]}" --staged-31 --extended --out "$root/internal/v3" --run-internal
python3 -B -m benchmarks.outline.report "$root/internal/v3"

"${biz[@]}" --staged-31 --extended
# Only after authorization
"${biz[@]}" --staged-31 --extended --out "$root/bizrouter" --run-external --max-usd "${REMAINING_USD_LIMIT:?}"
python3 -B -m benchmarks.outline.extended "$root"/{internal,bizrouter}/v3 --out "$root"
```

The offline comparison accepts one or more completed directories containing
`suite.json` and `report.html`. It checks matching inputs, worker, backend and
stage prompts. Keep rechecks in separate reports. Open `index.html` to inspect
the linked trials or use `models.csv` and `trials.csv`. A missing paired score
means at least one of the two outlines was unavailable.

The [eleven checks](../../benchmarks/outline/extended_score.py) cover headings, bullet counts, research
plan structure, evidence retention, sample and reduction placement, results
with uncertainties, figure placement, discussion, missing metadata, proposed
searches for both explanations and selected unsupported claims. The worker
copies linked evidence locally. A correct placement tests the model's selection
of a section. Figures have no pixel data and searches are never executed.
Review the questions and search phrases for meaning. For example, a search
restricted to galaxies needs justification when the source gives no object class.
This review prompt leaves the score unchanged. Author questions generate expected
worker warnings even on passing outlines. Avoid comparing pass rates directly
with the short suite, which uses different cases and scoring rules.

The [manuscript benchmark plan](../../docs/manuscript-plan.md)
describes a proposed follow-up using simulated observations and a hidden
evaluation key. Its [M1 checklist](../../docs/manuscript-plan.md#m1-checklist)
starts with an offline spectroscopy case.

## Compare output budgets

Use the completed suite above as the baseline. These two additional runs make 18
calls per model. The benchmark overrides the output limit only within each isolated
test process. The worker's default stays unchanged. The launcher verifies that the
previous suite used the same models, code revisions, inputs, effort and time limits.

```bash
"${bench[@]}" --run-internal --with-control --max-tokens 16384 --after "$out" --out "$out-16k"
"${bench[@]}" --run-internal --with-control --max-tokens 32768 --after "$out-16k" --out "$out-32k"
python3 -B -m benchmarks.outline.report "$out-16k"
python3 -B -m benchmarks.outline.report "$out-32k"
python3 -B -m benchmarks.outline.compare "$out" "$out-16k" "$out-32k" --out "$out-comparison"
```

For overlapping launches, add `--wait-seconds 3900` to the second run after the first
has saved its suite file. Each model waits for its own previous trials and control.
Use the same control selection at every budget. Open `index.html` in the comparison
directory for paired results, with `models.csv` and `trials.csv` for analysis.
Keep each report directory alongside the comparison so that its links work.

Comparison checks the hash of each gateway request against the 8,192-token baseline
after excluding the run ID and normalizing the token limit. A deadline or idle timeout
may leave usage unknown. Treat reported token totals as lower bounds in those cases.
Review the paired outcomes as well as the totals. Larger budgets run later, so
sampling variability and changing server load can also contribute to differences.

## Compare reasoning settings at 8,192 tokens

Use the Bash `bench` array from the run instructions. Start with an extraction control
for each setting. The second command reuses those controls and runs eight outlines
per admitted model and setting. The example compares the omitted setting and the
three lowest requested levels on outlines. The higher levels receive controls only.

```bash
sweep="paper_output/effort-$(date -u +%Y%m%dT%H%M%SZ)"
"${bench[@]}" --out "$sweep" --run-internal --probe-only \
    --efforts none minimal low default medium high xhigh
"${bench[@]}" --out "$sweep" --run-internal --resume --efforts none minimal low default
python3 -B -m benchmarks.outline.effort "$sweep" --outlines none minimal low default
```

The launcher rotates the settings across models. Each level overrides any configured
effort for this test. `default` omits the field, while `none` sends the string
`none`. A control with HTTP 200 and a completed, length-limited or invalid generation
qualifies for the outline phase. An incorrect extraction can still qualify. A rejected
request or interrupted control skips that model and setting. To overlap the two commands,
add `--wait-seconds 2400` to the second after the first has written its suite files.
For a controls-only report, omit `--outlines` and its arguments.

Open `index.html` for comparisons and links to each setting's report. The files
`trials.csv` and `models.csv` contain individual calls and per-model outline totals.
The report verifies the worker request fingerprints and provider payloads excluding
the effort field. It compares models that completed the controls in common as well as
all available results. Keep an eye on the different denominators.

The isolated benchmark records HTTP status, the presence of reasoning in the stream,
and the provider's `usage.completion_tokens_details.reasoning_tokens` count when
available. No reasoning content or error response bodies are saved. A blank token
count means the provider omitted the breakdown. A setting accepted over HTTP can
still be ineffective. Avoid inferring disabled reasoning solely from a short response
or missing stream fields.

## Review offline

Python 3.11 or later can run the scorer and its tests without the backend, model
credentials or network access. Use the same version of the case definitions and
evidence index that produced the inputs.

```bash
python3 -B -m unittest discover -s tests -p 'test_outline_benchmark.py'
python3 -B -m benchmarks.outline.report "$out"
```

Open `report.html` locally and select a comparison cell to inspect its timings,
inputs, claims, linked source excerpts, warnings and available outline. The report
writes `results.csv` for individual trials, `summary.csv` per model and `control.csv`
when controls exist. All run data stays under the ignored `paper_output/` directory.
Keep these files private. They contain internal model names, run IDs and generated text.
The suite does not save provider reasoning, raw streams or rejected outlines.

- **Published** means the worker produced a candidate in the isolated test workspace.
  The harness verifies the child snapshot, lineage, worker digest and token accounting.
- **Token cap** means the provider reported a length stop at the output budget.
  First output may include reasoning. First answer marks the start of answer text.
  A missing first answer on a capped call means no answer text was observed.
- **Structure** means a gateway completion failed the worker's local outline validator.
  Examples include empty required fields and inconsistent claim links.
- **Link check** means the worker failed after the response passed the structural check.
  This is consistent with an unknown evidence ID. The original cause cannot be proven
  from the retained telemetry alone. Other gateway failures retain their state codes.

All attempts count in the denominator. Only published outlines get rubric scores.
Blank cells indicate unavailable measurements. Paired scores require both candidates.
The report rejects missing terminal records, duplicate run IDs, mixed request hashes
for the same case, unexpected usage and inconsistent evidence indices.

**Evidence checks** test method–value proximity, signed precision, unit spelling,
measurement IDs on source bullets, sample size and passage, linked filenames, unexpected
numeric values and case-specific constraints. **Format checks** cover template headings,
one or two bullets per section, three introductory queries and two related work clusters.
A rubric pass requires both groups. Worker warnings and citations of table headings or
separators count separately. The report also identifies passes without either kind of flag.

For newly instrumented runs, `validation_field` and `validation_rule` in
`results.csv` and the run card identify the first local validation failure.
The harness observes the worker exception before transport. It saves neither
rejected text nor schema error messages. These fields are blank on older runs,
gateway failures and responses that passed validation. Stage labels alone
cannot identify a specific rule.

When the velocity bullet names both estimators, a later explicit attribution
of the 0.08 km/s uncertainty to cross correlation can satisfy the scope check.
A joint attribution or an explicit assignment to line centroid fails.

The numeric check recognizes a single target restated as 1 when the bullet
cites the applicable idea passage. It verifies explicit differences such as
`5 − 3 = 2 counts` on derived bullets with two cited measurements of the
same quantity and unit. The exception applies only to that expression.
Review other calculations manually. The report records accepted expressions
separately and leaves the worker’s original warnings visible. Rebuilding old
reports recomputes scores. Preserve original CSVs to distinguish scoring changes
from differences in new model output.

### Scientific review

Open `review.csv` for one row per published candidate. The run cards and
[review checks](../../benchmarks/outline/quality.py) use five questions.

| Dimension | What the author should verify |
| --- | --- |
| Relevance | Do the proposed searches address the study without assuming an object class? |
| Completeness | Are the sample, methods, measurements, figures and limitations covered? |
| Reasoning | Are comparisons, uncertainty statements and derived results justified? |
| Support | Does each assertion have evidence, including claims about prior work and figure interpretation? |
| Usefulness | Would the questions resolve missing details, or repeat available information? |

These are review prompts. Keyword matches and case checks can prioritize inspection.
A blank cell indicates no automatic finding. The prompts have no effect on strict
scores or the existing count of passes without worker or citation flags. Separate
the worker’s fallback questions for empty sections from questions written by a model.
A correct paraphrase can fail, and an invented explanation or
literature claim can pass. Examine the linked passages and research plan before using a
candidate. Repeat runs across different loads and inputs before choosing a deployment default.

To add a case, extend [cases.py](../../benchmarks/outline/cases.py), the independent expectations and scope rule
in [score.py](../../benchmarks/outline/score.py), the labels and notes in [view.py](../../benchmarks/outline/view.py), and the reference
and mutated examples in [the offline tests](../../tests/test_outline_benchmark.py).
Start a new run directory when changing inputs.
