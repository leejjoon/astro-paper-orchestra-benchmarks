# Astro Paper Orchestra Benchmarks

How well can a researcher trace a manuscript back to the observations, calculations
and papers behind it? This repository evaluates the [Astro Paper Orchestra workflow](https://github.com/leejjoon/astro-paper-orchestra/issues/2)
one stage at a time. The [velocity pilot](benchmarks/manuscript/README.md)
follows one manuscript through a source correction and a fresh build from a source packet.

**Available today** · Four inventory cases and thirteen outline trials, including
one repeat, four literature discovery cases, 25 attribution trials and four
literature synthesis cases. The verification suite reuses the 25 attribution
proposals and adds two new-value controls. The common commands export
controlled inputs and score saved JSON from any producer.
Python 3.11 or newer is sufficient. No API keys, application
checkout, model calls or third-party packages are needed for offline scoring.

## Quick start

From the repository root, list the suites, export one observing record into
a fresh directory and evaluate the included example.

```bash
python3 -m benchmarks list
python3 -m benchmarks export outline.extended band runs/band
python3 -m benchmarks score outline.extended band tests/fixtures/band.json
python3 -m benchmarks score manuscript.velocity correction tests/fixtures/manuscript.json
python3 -m benchmarks score materials.inventory velocity tests/fixtures/materials.json
python3 -m benchmarks score literature.discovery assisted tests/fixtures/literature.json
python3 -m benchmarks score related-work.attribution velocity tests/fixtures/attribution.json
python3 -m benchmarks score related-work.synthesis aperture-a tests/fixtures/synthesis.json
python3 -m benchmarks score verification.sources velocity-on-method tests/fixtures/verification.json
python3 -m unittest discover -s tests -b
```

To evaluate a new implementation, give it the exported files and save its
candidate separately. Replace the fixture path in the score command with
that file. The receipt identifies the suite, version, case and hash of the
canonical inputs. A score reports each check, with review leads where
available. Exit codes are 0 for a pass, 1 for a rubric miss and 2 for a
command or input error. A passing score still needs scientific review.

## Coverage

Each stage links to its acceptance criteria in the application tracker.
Planned stages describe work ahead. The catalog lists only runnable suites
as available.

| Stage | Evaluation | Status |
| --- | --- | --- |
| [Materials](https://github.com/leejjoon/astro-paper-orchestra/issues/5) | Source coordinates, method and value pairs, signed precision, missing information | [Inventory v1](benchmarks/materials/README.md) |
| [Outline](https://github.com/leejjoon/astro-paper-orchestra/issues/6) | Evidence links, scope, corrections, author questions, interpretation and proposed searches | [Short and extended v1](benchmarks/outline/README.md) |
| [Literature research](https://github.com/leejjoon/astro-paper-orchestra/issues/3) | Discovery, deduplication, required papers, relevance and date cutoffs | [Discovery v1](benchmarks/literature/README.md) |
| [Related work](https://github.com/leejjoon/astro-paper-orchestra/issues/4) | Passage support and comparison of findings across papers | [Attribution v1](benchmarks/related_work/README.md) and [Synthesis v2](benchmarks/related_work/synthesis.md) |
| [Figures](https://github.com/leejjoon/astro-paper-orchestra/issues/7) | Numerical data, panel references, plot provenance and replacements | Planned |
| [Writing](https://github.com/leejjoon/astro-paper-orchestra/issues/8) | Faithful manuscript sections, qualifiers and template integration | Planned |
| [Refinement](https://github.com/leejjoon/astro-paper-orchestra/issues/9) | Selective edits, preservation of approved text and rollback | Planned |
| [Verification](https://github.com/leejjoon/astro-paper-orchestra/issues/10) | Detection of planted numerical and citation errors and false alarms | [Sources v1](benchmarks/verification/README.md) |
| [Complete manuscript](https://github.com/leejjoon/astro-paper-orchestra/issues/11) | Correct a source, review dependent changes and rebuild the paper | [Pilot plan](docs/manuscript-plan.md) |

## Experiments and development

- [Manuscript verification](results/verification-2026-12.md) tests which
  numerical and citation errors the existing checks catch after opening review.
- [Literature synthesis pilot](results/synthesis-2026-12.md) tests whether
  writers update their argument when the researcher replaces a citation.
- [Model-assisted attribution](results/attribution-models-2026-12.md) compares three
  writers and reviewers, including the effect of applying the rules first.
- [Literature attribution results](results/attribution-2026-12.md) show which misleading
  claims survived review in two synthetic astronomy studies.
- [ADS and Semantic Scholar pilot](results/catalogs-2026-12.md) compares discovery
  and filling missing abstracts from matching DOIs.
- [Literature discovery pilot](results/literature-2026-12.md) compares search strategies
  and checks which papers reach the writer after author review.
- [Historical outline results](results/README.md) summarize 870 distinct attempts
  across multiple experiments. The public CSV contains aggregate counts.
- [Velocity pilot results](results/manuscript-velocity.md) cover the source
  correction, draft recovery and rebuild.
- [Extension guide](CONTRIBUTING.md) describes the suite interface, versioning,
  example artifacts and publication checks.
- [Optional live adapter](adapters/scicollab/README.md) contains the original
  launchers, comparison tools and instructions for private runs. Live runs
  require separate application and host checkouts. External inference can
  incur charges.

Keep credentials, unpublished research, raw responses and private reports
out of version control. Run experiments under `runs/` or `paper_output/`.

[Apache License 2.0](LICENSE) · [Source attribution](NOTICE)
