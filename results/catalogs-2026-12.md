# ADS and Semantic Scholar pilot · 28 December 2026

**Start astronomy searches with ADS.** On this radial velocity example,
adding Semantic Scholar to the two original searches grew the reading list
from 12 to 29 papers while recovering the same three targets. The strongest
result came from filling blanks in a separate Crossref list with abstracts
from ADS search hits. That made all four target papers eligible.

The [protocol](../benchmarks/literature/README.md#ads-and-semantic-scholar-comparison)
uses the [four studies and two query pairs](literature-2026-12.md) from the
earlier pilot. The live requests used Paper Orchestra `b3ba6d5`. The final
offline replay used that same application and benchmark `ffc4544` with clean
checkouts. No author references were supplied and no model calls were made.

## Search and automatic selection

Both catalogs returned all four search pages after retries. Each query
requested the first ten hits. The combined replay concatenated ADS and
Semantic Scholar hits per query and let the application's library merge them.
The combined search has twice the per-query result budget. The search
counts below use native rankings. Automatic selection checks the exclusive
January 2024 cutoff locally. A record with a date conflict may be blocked
even if the text matches.

| Queries | Catalog | Hits | Library papers | With abstract | Eligible | Pending | Blocked | Targets found | Targets eligible |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | ADS | 12 | 12 | 12 | 10 | 0 | 2 | 3/4 | 3/4 |
| Original | Semantic Scholar | 20 | 20 | 19 | 9 | 8 | 3 | 1/4 | 1/4 |
| Original | Both | 32 | 29 | 28 | 16 | 8 | 5 | 3/4 | 3/4 |
| Rewritten | ADS | 10 | 10 | 10 | 7 | 1 | 2 | 0/4 | 0/4 |
| Rewritten | Semantic Scholar | 20 | 20 | 17 | 5 | 10 | 5 | 0/4 | 0/4 |
| Rewritten | Both | 30 | 28 | 25 | 11 | 11 | 6 | 0/4 | 0/4 |
| All four | ADS | 22 | 22 | 22 | 17 | 1 | 4 | 3/4 | 3/4 |
| All four | Semantic Scholar | 40 | 40 | 36 | 14 | 18 | 8 | 1/4 | 1/4 |
| All four | Both | 62 | 57 | 53 | 27 | 19 | 11 | 3/4 | 3/4 |

The original ADS searches found Trifonov et al., SOAP and SOAP 2.0.
Semantic Scholar found Trifonov et al. Neither returned Coffinet et al.
in these pages. The fixed rewrites that worked well in Crossref found
none of the targets here. The rewritten ADS instrument search returned
a successful empty page. Some other queries had more results beyond the
first page. The unjudged hits may include relevant work, so these results
cannot establish overall search precision or coverage.

## Does filling missing abstracts help?

This exploratory replay held the earlier 20 Crossref results fixed.
For each provider separately, we copied a missing abstract only when
the same DOI had one distinct nonempty abstract among that provider's
four search pages. We kept the original titles, dates and ranking.
No target list or direct DOI lookup supplied metadata to this step.

| Fixed Crossref list | With abstract | Eligible | Pending | Targets eligible |
| --- | ---: | ---: | ---: | ---: |
| Original metadata | 7 | 3 | 17 | 2/4 |
| Filled from ADS | 10 | 6 | 14 | 4/4 |
| Filled from Semantic Scholar | 10 | 5 | 15 | 2/4 |

ADS filled both SOAP records. Semantic Scholar filled three other records.
This tests the effect on citation permission. It does not establish that
a paper supports a particular claim. Keep author review enabled.

## Provider availability

The application sent requests with each configured credential. ADS completed
four searches and four separate DOI lookups in eight attempts. Each lookup
returned the expected DOI with an abstract. Semantic Scholar completed four
searches and two DOI lookups in 16 attempts, including ten HTTP 429 responses.
The first two completed lookups returned SOAP and Coffinet et al. with abstracts.
Repeated rate limits stopped collection during the Trifonov lookup, before
the final SOAP 2.0 lookup. Neither missing lookup counts as a search miss.
These totals exclude preliminary connection checks.

Collection resumed from saved pages after rate limits. The initial run waited
ten seconds for retries. Subsequent runs spaced Semantic Scholar requests by
seven seconds and waited twenty seconds for retries. All nine search trials
and three enrichment trials replayed without network access. Raw records
and per-request logs remain private.

## Application enrichment recheck

Paper Orchestra `72a6ed2` and benchmark `0278d15` replayed the same saved
records from clean checkouts. Each run started from the same 20 Crossref
papers. This time the [application performed the lookups](../benchmarks/literature/README.md#exercise-the-applications-abstract-lookups-offline)
before automatic selection. The frozen DOI tables used only earlier topic
search hits. All 12 earlier trial results were reproduced, and a thirteenth
trial used ADS followed by Semantic Scholar for the remaining gaps.

| Lookup strategy | With abstract | Eligible | Pending | Targets eligible |
| --- | ---: | ---: | ---: | ---: |
| No enrichment | 7 | 3 | 17 | 2/4 |
| ADS | 10 | 6 | 14 | 4/4 |
| Semantic Scholar | 10 | 5 | 15 | 2/4 |
| ADS then Semantic Scholar | 12 | 7 | 13 | 4/4 |

ADS supplied three missing abstracts and Semantic Scholar supplied two
more after ADS. Eight papers still lacked abstracts in the saved pool.
The fallback contributed one extra eligible paper beyond ADS alone.
The four target papers were already eligible with ADS alone.

Each new abstract had a matching DOI and a recorded provider. No paper
identities, titles, dates, authors or original discovery sources changed.
All four controlled cases passed. Separately, a live ADS lookup for SOAP
returned an abstract to the writer. A repeat in the same workspace reused
the saved abstract with zero requests. Live Semantic Scholar fallback
availability remains subject to rate limits.
