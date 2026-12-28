# Literature discovery

Can a researcher see both instrumental and stellar explanations for a velocity shift,
identify why each paper appeared, and control the bibliography? This suite exercises
[the research step](https://github.com/leejjoon/astro-paper-orchestra/issues/3)
before any prose is written.

## Score an artifact offline

From the benchmark checkout, use Python 3.11 or later. Scoring requires only the
standard library. The [example artifact](../../tests/fixtures/literature.json)
shows the fields the evaluator reads.

```bash
python3 -B -m benchmarks export literature.discovery assisted runs/inputs
python3 -B -m benchmarks score literature.discovery assisted tests/fixtures/literature.json
```

Each case uses the same simulated measurements, reviewed outline and exclusive
January 2024 cutoff. The ranked fixture is constructed for testing. It mixes
real identifiers, short descriptions written for this suite and invented
controls with the 10.0000 prefix. Never send fixture identifiers to live services.

| Case | Expected behavior |
| --- | --- |
| assisted | Carry only the required calibration reference into drafting. Retain both queries for a repeat discovery. Report the missing and ambiguous identifiers. |
| automatic | Also allow the two instrument studies and the activity simulation. Withhold the graphite control despite matching words, an explicitly excluded paper and a paper published in the cutoff month. |
| reviewed | Start in assisted mode. Apply two approvals after discovery, reverse search rankings and follow SOAP 2.0's references. Preserve keys, notes, topics and the exclusion even when rediscovered. Keep the newly found SOAP paper pending. |
| outage | One search fails while a different query returns an empty list. Retain partial output and distinguish the two outcomes. |

The exporter writes a flat directory. Use idea, log, policy, bibliography and
identifier files as author inputs. Read the outline and scenario separately.
Keep the frozen catalog in the search backend. For the reviewed case withhold
`decisions.yaml` until after the initial selection. Use `reading_list` and
`citation_map` from the application JSON outputs and a `bibliography` array of
key and DOI pairs parsed from actual BibTeX. Include `initial_keys` mapping
the first run's keys to bare lowercase DOIs for the reviewed case.

A strict pass requires all named checks. Discovery measures unique topic and
citation hits against the case's desired new papers. Excluded papers, cutoff
conflicts and distractors count as extra hits. Selection measures the eligible
set against the desired writer inputs, including required references.
A pending paper can be a successful discovery. Precision is null when nothing
was selected. The evaluator also compares the eligible records with both
exports so that a correct reading list cannot hide a wrong bibliography.

## Exercise the application

Use a Python environment with the Paper Orchestra requirements installed,
including bibtexparser 1.x. The application checkout needs the research
and review-literature commands from revision f735452 or later. Use new output
directories. These commands save private run data under the ignored runs folder.

```bash
python -B -m adapters.literature --app ../paper-orchestra --out runs/reading-list
python -B -m benchmarks score literature.discovery automatic runs/reading-list/automatic/candidate.json
```

Read `report.json` and each case's `commands.json` for the revision, input
digest, checks, counters, exit codes and duration. Exit 1 means at least one
rubric miss. Exit 2 indicates an execution or artifact error. In the outage
case the application intentionally returns 3 after saving the partial report.

## Public catalog pilot

The [optional Crossref adapter](../../adapters/crossref.py) collects real public
metadata separately from the constructed cases. The first command below makes
up to 24 public requests. No model or private author material is involved.
The second command reuses saved records with no network access.

```bash
python -B -m adapters.crossref --app ../paper-orchestra --collect --raw runs/catalog --out runs/pilot
python -B -m adapters.crossref --app ../paper-orchestra --raw runs/catalog --out runs/replay
```

Each strategy uses the same outline, replacing only the search terms. Take the
first ten journal articles per bibliographic query through December 2023.
Direct uses the original questions. Reformulated uses two fixed rewrites.
Hybrid combines both pairs and follows the first ten DOI-bearing references
of each original top result. Replay all three in automatic mode with no author
papers. No live search provider is added to the application.

The instrument targets are [Trifonov et al.](https://doi.org/10.1051/0004-6361/201936686)
and [Coffinet et al.](https://doi.org/10.1051/0004-6361/201833272). The stellar
activity targets are [SOAP](https://doi.org/10.1051/0004-6361/201219115) and
[SOAP 2.0](https://doi.org/10.1088/0004-637X/796/2/132).
The constructed catalog also uses [Cersullo et al.](https://doi.org/10.1051/0004-6361/201833852)
as an author requirement and [Aigrain et al.](https://doi.org/10.1111/j.1365-2966.2011.19960.x)
as an author exclusion for this study.

Keep open-catalog target recovery separate from closed-pool precision. Other
retrieved works can be relevant. The four targets do not exhaust the literature.
Catalog seconds sum recorded HTTP times for the strategy, excluding pacing
and local replay. Shared responses are counted within each strategy. Pending
counts approximate the review queue. No human editing time is measured.

## ADS and Semantic Scholar comparison

Use the Paper Orchestra environment. Configure `ADS_API_TOKEN` and
`SEMANTIC_SCHOLAR_API_KEY` in the application checkout or the environment.
Only the first two commands need credentials and network access. Each one
calls the application's catalog client for four public topic searches and
four separate DOI checks. Each request can retry once. A repeated HTTP 429
stops that collection. The adapter saves completed pages and failed attempts
in a private directory without recording request headers.

```bash
python -B -m adapters.catalog_pilot --app ../paper-orchestra --raw runs/providers --collect ads
python -B -m adapters.catalog_pilot --app ../paper-orchestra --raw runs/providers --collect s2
python -B -m adapters.catalog_pilot --app ../paper-orchestra --raw runs/providers --out runs/comparison
```

After an interrupted run, choose a new raw directory and add
`--resume-from runs/providers` to both collection commands. Completed
pages are copied and only missing requests are retried. Use that new
directory for replay. The output directory must also be new.

For each of the original questions, fixed rewrites and their union, compare
ADS, Semantic Scholar and both catalogs together. Preserve native ranking
up to ten hits per provider per query. Feed the combined pages in ADS-first
order to the application's frozen catalog. The application handles identities,
dates, conflicts and automatic selection. Discovery counts target DOIs before
the cutoff check. Eligibility counts the targets in the resulting bibliography.
A missing page leaves the trial incomplete. An empty successful page counts.

To repeat the separate abstract experiment, add `--crossref-raw runs/catalog`
to offline replay, using the saved Crossref snapshot from the earlier pilot.
Keep its rewritten search results fixed. For each provider, fill blank
abstracts only when one distinct abstract for the same DOI occurs among its
four topic searches. Skip conflicting versions and preserve existing abstracts.
The four direct DOI checks never feed either experiment.

### Exercise the application's abstract lookups offline

With Paper Orchestra revision `72a6ed2` or later, run the following from the
benchmark checkout with the two saved snapshots described above.

```bash
python -B -m adapters.catalog_pilot --app ../paper-orchestra --raw runs/providers \
  --crossref-raw runs/catalog --app-enrichment --out runs/abstract-replay
```

The CLI receives unmodified Crossref hits and a separate frozen lookup table
for each provider. Those tables contain only matching DOIs from topical search
pages. Identical rows collapse and distinct matches remain visible for review.
An empty page means the DOI was absent from those saved hits. This simulation
does not measure live DOI coverage. It excludes the four direct target lookups.
The adapter checks the writer exports and counts new abstracts by recorded
source for ADS, Semantic Scholar and ADS-first fallback.
