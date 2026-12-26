# Adding a benchmark

Start with the scientific error to detect. Give one valid answer and one
near miss that differs only in the property under test. Decide whether a
failure is attributable to input preparation, the candidate or the evaluator.

## Suite interface

Implement the [Suite protocol](benchmarks/catalog.py) in a stage package.
Register a stable `stage.suite` name and declare the rubric version.
Run the commands from the repository root with the Python standard library.

| Member | Contract |
| --- | --- |
| `version` | Positive integer identifying the case definitions and scoring behavior |
| `cases()` | Ordered tuple of distinct, stable case names |
| `inputs(case)` | Mapping from simple filenames to UTF-8 text. Include only generator-visible inputs. |
| `evaluate(case, artifact)` | Accept a decoded JSON object. Return a JSON object with `strict` and named boolean `checks`. Raise `ValueError` for malformed inputs. |

Keep expected claims, accepted alternatives and tolerances separate from
generator inputs. Include evidence locations for failures where possible.
Check related values together, including method, unit, sample and uncertainty.
Add human review prompts for scientific judgments the code cannot establish.
The current text interface covers tables and captions. Introduce and test
a versioned binary-asset manifest before adding image or PDF inputs.

Add a valid synthetic output under `tests/fixtures/` and mutation tests under
`tests/`. Check that the same data yields the same input fingerprint on
export and scoring. Update the catalog and README together. Add an execution
adapter only when an experiment needs one. Core evaluation must work with
an already saved artifact and must never initiate inference.

## Experiment records

Record the benchmark commit, suite version, input fingerprint, producer
revision, effective settings, attempted cases, completions, checks, reviewer
decisions and resource use in the private experiment directory. Keep failures
and rechecks distinguishable. Count repeated trials separately from independent
scientific cases. Reserve unpublished cases for claims about generalization.

Increment the suite version for changes to inputs or strict grading. Retain
the original counts and revision when rescoring historical artifacts. State
when two sets of results have different denominators or grading rules.

## Before sharing

Run `python3 -B -m unittest discover -s tests -b` in a clean checkout.
Use only redistributable synthetic examples. Review the staged diff for
credentials, private filenames, model aliases, run IDs, prompt traces and
unpublished data. Publish only reviewed aggregate results under `results/`.

### Credential checks

Keep provider credentials outside the checkout. Before committing, inspect
the staged filenames and check the staged changes with Gitleaks 8.30.1.

```bash
git diff --cached --name-only
gitleaks git --staged --redact=100 .
```

The credential workflow verifies the scanner download and runs a redacted
history scan on pushes and pull requests. That check happens after upload.
If a real credential reaches a remote, revoke or rotate it immediately.
Keep the value out of issue reports, logs and test fixtures.
