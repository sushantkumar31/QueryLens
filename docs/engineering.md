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
    Recorded[Five published studies] --> Demo[Static browser demo]
```

## One study, step by step

1. [database.py](../src/querylens/database.py) generates customers, products, orders and line items in batches of 1,000 orders. Money is stored as integer minor units. The seed and distribution are recorded. In skewed runs roughly 80% of orders target the first 1% of customers.
2. [study.py](../src/querylens/study.py) freezes one snapshot through SQLite backup and records its fingerprint. [workload.py](../src/querylens/workload.py) defines five reads, an insert and an update. The three profiles assign different frequencies to the same measured operations.
3. [plans.py](../src/querylens/plans.py) extracts direct columns from supported WHERE, JOIN and ORDER BY clauses. It skips known integer primary keys, deduplicates candidates and considers compound keys in encounter order. The parser keeps raw execution-plan text, including unknown entries.
4. [benchmark.py](../src/querylens/benchmark.py) makes a fresh copy for each new index set, creates the indexes and runs ANALYZE on them. The engine times execution and result fetching. It checks ordered results directly and compares unordered results as sorted rows with duplicates preserved.
5. [recommender.py](../src/querylens/recommender.py) scores configurations, then checks the greedy proposal on fresh pairs. [reporting.py](../src/querylens/reporting.py) exports the results and compares matching configurations across runs.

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
- **Verification** alternates baseline-first and candidate-first order across four pairs. At least three pairs must satisfy the limits and save more than 1%. This checks repeatability. It does not establish statistical significance.
- **Regressions** use the percentage change in median latency relative to the baseline. Check plan changes, competing processes and repeated runs before diagnosing a slowdown.
- **Resource limits** include a 512 MiB input cap and cooperative 30-second backup and SQL deadlines. Trial copies up to 64 MiB use memory, with larger trials on disk.

## Deployment boundary

[server.py](../src/querylens/server.py) accepts bounded settings for synthetic studies on loopback. The [dashboard](../src/querylens/web/app.js) requests a job, polls its status and loads the completed results. The [site builder](../scripts/site.py) packages only the five listed studies and rebuilds their exports. GitHub Pages never receives local jobs.

See [the eight experiments](study.md) for the measured outcomes and limitations.
