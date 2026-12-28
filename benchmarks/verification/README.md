# Verification on controlled openings

Do the existing numerical and citation checks catch the faults that escaped
opening review? Use the same 25 [attribution proposals](../related_work/README.md)
including the withheld ones. Two additional controls change only the author's
value to a new value absent from the record. Keep these controls separate.
The optional private synthesis set contains eight previously rated openings.

## Reading the results

- Run the application's numerical check on the idea and experimental log.
  These studies have no figures. A warning on a cited literature value also
  present in the supported control is background noise for this comparison.
- Check all citations using the application's full mode against a local
  Papertrail-compatible index of invented, sectioned research notes. The
  synthesis notes use the supplied abstract sentences as their entire text.
  The index includes the excluded paper to distinguish policy from support.
- Count a semantic citation alert for a final `partially_supported` or
  `not_supported` verdict. Report missing-paper, missing-verdict and
  quote-verification failures separately. Report numbers absent from a
  cited paper separately as hints.
- A detection must point to the affected sentence. Compare with its supported
  counterpart to distinguish a new signal from a persistent warning. Only
  the extra method citation is suspect in the grouped example. An omitted
  sentence cannot receive a line-level alert. A warning elsewhere earns no
  credit. Also measure how many supported drafts receive warnings.
- The combined policy is the union of the two alert sets. Preserve separate
  counts for numerical hints, incomplete decisions and overlap. Inspect
  explanations before drawing conclusions about cause. The private synthesis
  readings are qualitative diagnostics, separate from the fixed-case rubric.

## Internal run

Use the internal registry and Python environment described in the
[attribution setup](../related_work/README.md#compare-writers-and-reviewers).
The adapter uses the real application functions behind the CLI, including
citation parsing, full-paper prompts, native verdict caching, quote checks
and numerical annotations. A precomputed section map suppresses the optional
summary request. The internal provider supplies structured responses to
the checker's model callback. Each library has its own local database,
cache and serial request stream. Up to four libraries run concurrently.
The adapter never publishes to Papertrail or applies edits.

```bash
run=(python -B -m adapters.verification --app ../paper-orchestra
     --backend "${SCICOLLAB_ROOT:?}" --registry "${SCICOLLAB_PROVIDER_DIR:?}"
     --model "${MODEL_A:?}" --out runs/verification)
"${run[@]}"
"${run[@]}" --execute
```

Optionally add `--synthesis runs/synthesis-v1` to both commands for the
private synthetic openings. Use only synthetic, redistributable inputs.
The preview verifies availability and reports a call ceiling. Each full
read is limited to 8,192 output tokens or the configured maximum if lower.
Keep live prompts, responses, model identities and per-draft files private.

## Score offline

```bash
python3 -B -m benchmarks score verification.sources velocity-on-method tests/fixtures/verification.json
python3 -B -m adapters.score_verification --app ../paper-orchestra --run runs/verification
```

The first command scores one saved artifact. Supply the exported input
fingerprint, a list of numerical findings (line and number) and a verdict
for every citation key on every cited line. See the [minimal example](../../tests/fixtures/verification.json).
A strict pass requires complete decisions, the correct decision and no
alerts on unrelated lines. A persistent warning can fail this check.

The second command uses the original clean application checkout and the
original trial set. Include the same optional `--synthesis` directory as
during collection. It rebuilds each corpus and cache from scratch, checks
each requested prompt and schema against the private records, then checks
every output against the original report. No inference service is needed.
It writes `scores.json` in the run directory.

Use the paired counts to ask what actually changed. Compare each flawed
draft with the unchanged study control, matching a numerical finding by
line and number and a citation alert by line and paper. For example, a
warning for the same literature value on both drafts earns no detection
credit. A raw hit counts a warning on the target even if it was already
present. Keep the extra two numerical controls outside the paired counts.
See the [first run](../../results/verification-2026-12.md) for interpretation.
