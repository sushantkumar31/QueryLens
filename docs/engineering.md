# How QueryLens selects indexes

A local study measures alternative schemas against the same data. The public dashboard reads the saved measurements and can rank them under different limits.

```mermaid
flowchart TD
    CLI[Command line] --> Study[Study coordinator]
    Local[Local dashboard] --> Server[Loopback HTTP server]
    Server --> Study
    Study --> Snapshot[Read-only source to frozen snapshot]
    Study --> Workload[Seven parameterized operations]
    Workload --> Candidates[SQLGlot candidate extraction]
    Candidates --> Search[Greedy or exhaustive search]
    Snapshot --> Lab[Isolated SQLite trial]
    Search -->|Index set| Lab
    Lab -->|Plans, timings and storage| Search
    Search --> Verify[Paired verification of greedy proposal]
    Verify --> JSON[results.json]
    JSON --> Reports[HTML and CSV]
    JSON --> Local
    JSON --> Compare[Regression comparison]
    Recorded[Nine published studies] --> Demo[Static browser demo]
```

## One study, step by step

1. [database.py](../src/querylens/database.py) generates customers, products, orders and line items in batches of 1,000 orders. Money is stored as integer minor units. The seed and distribution are recorded. In skewed runs roughly 80% of orders target the first 1% of customers.
2. [study.py](../src/querylens/study.py) freezes one snapshot through SQLite backup and records its fingerprint. [workload.py](../src/querylens/workload.py) defines five reads, an insert and an update. The three profiles assign different frequencies to the same measured operations.
3. [plans.py](../src/querylens/plans.py) extracts candidate keys from SELECT scopes using the schema of the frozen snapshot. The parser keeps raw execution-plan text, including unknown entries.
4. [benchmark.py](../src/querylens/benchmark.py) makes a fresh copy for each new index set, creates the indexes and runs ANALYZE on them. The engine times execution and result fetching. The equivalence rules below distinguish ordered groups from unordered results.
5. [recommender.py](../src/querylens/recommender.py) scores configurations, then checks the greedy proposal on fresh pairs. [reporting.py](../src/querylens/reporting.py) exports the results and compares matching configurations across runs.

## Schema and B-tree ordering

SQLite's `table_info` identifies single-column INTEGER PRIMARY KEY lookups. The engine skips these and checks `index_list` and `index_xinfo` for existing leftmost prefixes. An index on (genre, title) covers (genre) but does not generally cover (title) alone. It also leaves (genre, price) eligible. Partial indexes do not provide unconditional coverage. Only key fields before an expression or non-BINARY collation count. A full reversal of scan direction is allowed. Mixed sort directions can require different keys. Aliases are grouped separately, including self-joins. CTE references are skipped, while direct base-table predicates inside them can contribute. This conservative heuristic can miss useful indexes or propose redundant ones for complex scopes, implicit collations or generated columns.

SQLGlot groups direct predicates by table. Equality and IN columns come first, followed by range comparisons, BETWEEN and join columns, then ORDER BY columns. Repeated columns keep their first position. For example, `WHERE price < ? AND genre = ? ORDER BY title` suggests (genre, price, title). Equality narrows the B-tree to one prefix before the range scan. Ordering within that range may still require a separate sort. The engine measures each proposed configuration. Without a connection, candidate extraction uses the bundled schema in memory and makes no primary-key assumptions about unfamiliar tables.

Custom JSON operations are checked for statement type and compiled with bound parameters by SQLite during plan inspection. An SQLite authorizer restricts actions on trial copies. The single-query comparator optimizes the highest-frequency read. A read-only workload has no measured write penalty.

## Scoring and search

For configuration S, the estimated cycle cost in nanoseconds is

```text
cost(S) = sum(frequency × median statement time under S)
gain    = cost(current) − cost(trial)
score   = gain / max(1, additional bytes)
```

The sum includes writes. A slower update reduces the gain more when updates are frequent. Storage is the change in occupied SQLite pages multiplied by the page size. The write limit compares weighted write cost with the no-index baseline.

At each step greedy selects the highest scoring feasible change that reduces current cost by more than 1%. It can replace a shorter prefix with a compound index. Trials are cached by index set. The naive and single-query comparisons can exceed the limits.

With C candidates, greedy considers O(C²) configurations. A pair of indexes that only helps together can be missed. Exhaustive search evaluates all 2^C subsets for up to eight candidates, including overlapping prefixes. Storing raw samples takes O(configurations × operations × repetitions) space, plus plans.

## What the results mean

- **Latency** uses warm runs. Reports include the median, mean, range, nearest-rank p95, sample standard deviation and throughput estimated from the reciprocal mean.
- **Writes** use RETURNING inside a savepoint. Rollback restores the same starting state. Durable commits, contention and index construction time are excluded.
- **Verification** alternates which side runs first across 4–20 even pairs. At least ceiling(0.75 × rounds) must save over 1%, with a median paired gain above 1%, a nonnegative lower bootstrap bound and both resource limits met on every pair. No proposal means no interval. This is a conservative screening rule, not a significance test.
- **Regressions** use the percentage change in median latency relative to the baseline. Check plan changes, competing processes and repeated runs before diagnosing a slowdown.
- **Resource limits** include a 512 MiB input cap and cooperative 30-second backup and SQL deadlines. Trial copies up to 64 MiB use memory, with larger trials on disk.

## Bootstrap confidence intervals

QueryLens uses a local random generator seeded with 42 and 1,000 resamples with replacement. Each resample computes 100 × (baseline median − candidate median) / baseline median. The nearest-rank 2.5th and 97.5th percentiles are stored as `ci95_low_pct` and `ci95_high_pct`. Positive values indicate savings. An interval spanning zero includes both speedups and slowdowns.

Verification resamples the matched pairs of weighted cycle costs together. The interval belongs to the proposed configuration, including when verification is inconclusive. With no proposal the bounds are null. In contrast, `querylens compare` independently resamples the raw query timings from two runs. Its interval describes improvement, so the sign is opposite to the regression percentage. Scalar-only comparisons retain the original three metrics.

Four pairs give limited precision. These intervals describe observed variation and cannot correct systematic bias, dependence between timings or configuration selection effects. The interval screens verification only. Regression flags use the configured threshold. Earlier records use their original rules. Comparisons across the 2.2 timing boundary are rejected. Historical reports without interval fields remain readable.

## Equivalence and resource boundaries

- SQLGlot resolves outer ORDER BY columns and ordinals. Projected numeric keys retain group order, with duplicate-preserving comparisons inside ties. No outer order, text keys with unknown collations, expressions and hidden keys use a multiset check. This cannot detect every ordering change. Use a total order for LIMIT and OFFSET. A changed subset fails closed. Random and connection-state functions are restricted, but repeatability remains the workload author's responsibility.
- On the first write warm-up of each configuration the SQLite authorizer records potential main-table writes, including trigger and cascade targets. Before rollback, QueryLens streams a typed row digest for each target, including addressable rowids, with primary-key ordering for WITHOUT ROWID tables. SQLite changes are checked against the no-additional-index run. Hashing occurs outside timing, once per operation per copy. It costs a scan of affected tables and can warm caches. Later repetitions compare returned rows and row counts. This detects differing final states, not identical mistakes across both runs, external side effects or all nondeterminism.
- Reads and RETURNING results are consumed in bounded batches. Only execution and fetching contribute to reported latencies. The default row cap is 100,000 (adjust with `--max-rows`). Each result has an approximate 16 MiB value-size limit, with a 4 MiB SQLite length limit. A workload is capped at 1 MiB, 64 operations and 16 candidate indexes. `--max-frequency` defaults to one million. These are cooperative safeguards, not process-level isolation or a hard aggregate memory ceiling.
- Custom SQL uses a restricted SQLite authorizer with trusted schema disabled on trial connections. The local dashboard validates Host, Origin, token and input bounds and serves allowlisted files. Keep its working directory private and never forward the port to an untrusted network.

## Measured Pareto frontier

One trial dominates another if it uses no more weighted cycle time, occupied bytes or weighted write time and improves at least one. The frontier contains all undominated measured trials, including ties and possible budget violations. The report uses trial numbers and the dashboard computes the same relation for older studies. Pairwise comparison costs O(T²) for T measured configurations. It makes no extra database calls and confers no verification status.

## Deployment boundary

[server.py](../src/querylens/server.py) accepts bounded settings for synthetic studies on loopback. The [dashboard](../src/querylens/web/app.js) requests a job, polls its status and loads the completed results. The [site builder](../scripts/site.py) packages only the nine listed studies and rebuilds their exports. GitHub Pages never receives local jobs.

See [the eight experiments](study.md) for the measured outcomes and limitations.
