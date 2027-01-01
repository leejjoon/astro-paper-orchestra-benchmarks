# Two-night velocity correction · v2

[Application issue #11](https://github.com/leejjoon/astro-paper-orchestra/issues/11)
asks whether an author can correct an observation after approving a draft,
retain unrelated edits and give someone else enough information to rebuild
and question the result. This public development case exercises the workflow
with scripted decisions. The [larger study](../../docs/manuscript-plan.md)
also calls for hidden cases, richer observations and independent human review.

## Score a saved pair

Run from the benchmark repository with Python 3.11 or later.

```bash
python3 -m benchmarks export manuscript.velocity correction runs/inputs
python3 -m benchmarks score manuscript.velocity correction tests/fixtures/manuscript.json
```

The exported files contain eight paired velocities and one correction.
Give the author only observations.csv until the first review has finished.
The optional producer uses additional fixed study materials in the application.
The scoring key stays in suite.py. Neither the generator nor the producer
reads it. The case is public and unsuitable for blinded evaluation.

Seed 47219 generates four first-night velocities per star and balanced
scatter around two fixed mean shifts, in integer hundredths of a metre per
second. Take night two minus night one for each pair. Each shift has an
assigned independent standard error of 0.40 m/s. The mean has standard
error 0.40 / √4. Subtract the comparison mean from the target mean and
combine the two errors in quadrature. Round only the reported values.
Treat comparison stability as an assumption open to review. These are
synthetic velocity measurements. The pilot skips spectrum extraction.

## Run the controlled experiment

Use a trusted checkout of Astro Paper Orchestra with the author review
commands and the velocity example (tested with 5a3f727). Activate an
environment with its Python dependencies including Matplotlib. Install
pdfLaTeX with AASTeX dependencies, BibTeX and Poppler's pdftotext.
Use a new output directory for each attempt.

```bash
python -m adapters.manuscript --app ../astro-paper-orchestra --out runs/trial
python -m benchmarks score manuscript.velocity correction runs/trial/candidate.json
```

The producer copies the example, computes estimates, redraws the panels,
indexes the materials and uses a fixed outline and local literature. It
builds an approved draft, applies the correction, tries the now-stale
review, checks the original text against the new log and relinks the
outline. It proposes the changed lines from the regenerated draft against
the approved text. The author accepts those changes and rebuilds. This
tests a scripted repair. A researcher still needs to decide which sources
to change and what the observations imply. No inference service is used.

Private run records include run.json (versions, seed and study hashes),
steps.json (arguments, expected and actual exit, elapsed seconds, file
hashes before and after each application command), objects/ (file contents),
the study, plots, decisions, proposed edits and command logs. The previous
round is restored in restored/ and compared byte for byte. Generated PDF
metadata and review IDs may vary. Keep the run directory out of Git.

The [reference artifact](../../tests/fixtures/manuscript.json) shows the
JSON schema. It trims the command count, review tokens, working paths and
PDF header from a development rehearsal. Supply approved and revised records with the TeX, log,
measurements, plot digest, panels, warnings and decisions. Include stale
review outcomes, recovery status and the reader's rebuild results. The
rubric checks the fixed wording, line changes, uncertainties, provenance,
decision binding and rendered estimates. It trusts recorded observations
such as recovery and hashes. Inspect the files to audit those claims.
A strict pass cannot establish citation support, visual quality or the
validity of other prose styles. The correction IDs use the adapter’s
`line-N` convention. The stale passage check scores locations and values
only. Reviewers must still evaluate the explanation of each warning.

Rubric v2 keeps artifact schema 1. It rejects contradictory decisions and
binds estimates to labels in both PDF prose and the table. The rendered
table check expects the column order extracted by Poppler in this fixed
example. A different extraction order can require manual inspection.
The [original report](../../results/manuscript-velocity.md) records the
v1 result at its original commit.

## Independent reader

Give the reader only handoff/ and this benchmark checkout. Inspect the
trusted sources before compiling. The manifest detects changes since
packaging but cannot authenticate the sender. From the benchmark root
with the same TeX and Poppler tools, run the following in a fresh folder.

```bash
python3 -m adapters.manuscript --rebuild /path/to/handoff --out runs/reader
```

1. Inspect final_refined_paper.pdf, Figure 1, Table 1, the bibliography
   and build.log. The build runs pdfLaTeX, BibTeX and two more pdfLaTeX
   passes without shell escape. Check label placement and readability.
2. Find the corrected target in the table, follow its TeX comment to
   materials.json and sources/log.md, then recompute it from observations.csv
   and correction.csv. Compare panel b and its standard error with values.json.
3. Record the time and any edits, unresolved questions and discrepancies
   independently. Check decisions.json afterward. Discuss whether drift
   explains the signal, what would establish comparison stability and
   which claims require reading the cited papers. Resolved citation keys
   alone cannot answer these questions.
