# Literature discovery pilot · December 2026

**Keep author review enabled.** Rewriting two searches surfaced all four
reference studies in this radial velocity example. Automatic selection allowed
only the two instrument studies into the bibliography. Both stellar activity
studies were still waiting for review. A [follow-up replay](#automatic-selection-recheck)
resolved the synthetic false positive and increased the number of papers
waiting for review in all three public searches.

The [suite and replay instructions](../benchmarks/literature/README.md) describe
the four target papers, author inputs, controls and date cutoff. The initial runs used
`literature.discovery` v1 at benchmark commit `ce665fe`, Paper Orchestra
`f735452` and Python 3.11.18. Both checkouts were clean. No model calls were made.

## What the researcher controls

The four cases use one simulated study and a fixed, fully judged catalog.
Three passed all checks. The expected set changes with the researcher's decisions.

| Case | Eligible / expected | Result |
| --- | ---: | --- |
| Assisted | 1 / 1 | Only the author's required reference was eligible. |
| Automatic | 5 / 4 | All four intended papers and one unrelated graphite control were eligible. |
| Reviewed | 3 / 3 | The required paper and two approvals survived a change in ranking. The exclusion, notes and citation keys persisted through rediscovery. |
| Outage | 1 / 1 | The workflow kept partial results and distinguished a failed search from an empty result. |

Automatic selection missed the decisions and selection checks. It achieved
80% precision and 100% recall on this constructed set. The synthetic graphite
paper had an abstract and shared the words “zero point corrections” with an
instrument search. The [real graphite record](https://doi.org/10.1016/0008-6223(75)90255-9)
in the public search had no abstract and stayed pending.

## What public searches recovered

Each pair of Crossref queries returned ten journal articles per query through
December 2023. Paper Orchestra processed saved records in automatic mode with
no author-supplied references. “Eligible” means the writer may cite the paper.
“Pending” counts records awaiting a decision. One additional DOI in the direct
and hybrid trials had an ambiguous identity and is outside both counts.

| Strategy | Unique DOIs | Targets found | Targets eligible | All eligible | Pending | Requests | HTTP seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original queries | 20 | 1/4 | 0/4 | 5 | 14 | 2 | 9.654 |
| Rewritten queries | 20 | 4/4 | 2/4 | 7 | 13 | 2 | 11.155 |
| Both pairs plus references | 57 | 4/4 | 2/4 | 12 | 44 | 24 | 33.258 |

The original searches found only [SOAP 2.0](https://doi.org/10.1088/0004-637X/796/2/132)
among the four targets. The rewrites also found [SOAP](https://doi.org/10.1051/0004-6361/201219115)
and both instrument studies. The initial application required an abstract and a shared
query term for automatic approval of search hits. Both SOAP records lacked
abstracts in this snapshot. Combining the queries and following references
added 31 pending decisions over the rewrites alone without recovering another
target. Other hits may still be scientifically valuable.

## Automatic selection recheck

Paper Orchestra `6bd3837` evaluates each search separately. For example, when
a query names HARPS, the automatic rule looks for HARPS in both title and
abstract. For queries without such a name it requires a majority of the
distinct search terms overall and at least two in the abstract.

All four controlled cases passed. Automatic selection kept all four intended
papers and withheld the synthetic graphite paper, raising precision from
80% to 100% at unchanged 100% recall on this fixture.

| Saved Crossref search | Eligible before → after | Pending before → after | Targets eligible in both runs |
| --- | ---: | ---: | ---: |
| Original queries | 5 → 2 | 14 → 17 | 0/4 |
| Rewritten queries | 7 → 3 | 13 → 17 | 2/4 |
| Both pairs plus references | 12 → 5 | 44 → 51 | 2/4 |

The two instrument targets remained eligible in the rewritten and combined
searches. The missing abstracts still prevented automatic selection of both
activity targets. The stricter rule also withheld a potentially useful
photometry paper that matched five of ten terms. Fewer approvals increase
the review workload and do not establish better precision on real records.

This offline replay used benchmark `4c757c4` and the unchanged v1 rubric.
Both checkouts were clean. All seven input fingerprints matched the initial
runs. The same cases informed the change, so this is a regression check.

## Limits and next test

The target papers were known when the fixed rewrites were written. This is
an exploratory comparison on one outline. The other hits have no independent
relevance grades, so we cannot estimate public search precision. Request times
sum the recorded HTTP durations for each strategy and exclude pacing. No one
timed the review process.

Both initial Semantic Scholar requests returned HTTP 429. ADS credentials
were unavailable. Neither provider received a scientific score. These trials
measure Crossref retrieval and local selection only. The saved pages and
per-run reports stay outside version control. A new query can return a
different ranking.

For the next trial, choose targets independently before rewriting queries,
try a second catalog for missing abstracts and record which papers the
researcher approves and why. Compare review time with and without following
references.
