<!-- Generated from docs/ANALYSIS.md. Maintain the canonical source in docs/. -->
# SQL analysis and SQLite contention trials

## Inspect a statement

```python
from querylens.analysis import analyze, join_order

report = analyze("SELECT o.order_id FROM orders o JOIN customers c ON c.customer_id=o.customer_id WHERE c.city='Pune'")
print(report["joins"], report["predicates"], report["fingerprint"])
print(join_order({"orders": 10000, "customers": 500}, {("orders", "customers"): 0.002}))
```

SQLGlot parses one statement of up to 65,536 characters. Pass `dialect="postgres"` for PostgreSQL input. The normalized SQL can contain sensitive literal values. Only the fingerprint replaces ordinary literals with placeholders before hashing the dialect and rendered tree with SHA-256. `duplicate_groups(ops)` groups operation IDs by this shape, preserving input order. Equal hashes suggest a shared template, without establishing equal results or costs.

Table extraction excludes CTE references resolved by scope. Join dependencies use qualified aliases in ON clauses and conservatively include preceding sources when no dependency can be identified. Predicate eligibility highlights a bare column on the left of common comparisons. Actual index coverage depends on schema, collation, selectivity and the optimizer. The existing SQLite candidate engine handles composite keys and schema inspection. Diagnostics flag repeated expressions, functions on filtered columns, possible repeated scans and sorts for review.

`rewrite(path, sql, params)` accepts a narrow SQLite rule. For example, `SELECT order_id FROM orders WHERE customer_id=? AND 1=1` loses its redundant final condition. The check skips writes, explicit function calls, joins, limits, subqueries and views. It compares result metadata and typed rows, preserving duplicates and NULLs, and requires exact sequence equality with ORDER BY. Both queries run read-only on an in-memory snapshot with a 10,000-row comparison limit. Verification applies to the supplied data and parameters only. No change is applied to the source. Use trusted local inputs.

## Algorithm costs

- A fingerprint map needs expected linear grouping time in the number of statements after parsing and linear space for IDs. Rendering nested expressions individually can require quadratic work in tree size.
- `plan_graph(plan)` accepts SQLite plan dictionaries with id and parent. A queue and stack visit each node once in breadth-first and depth-first order. Time and auxiliary space are O(V + E). Duplicate IDs and cycles are rejected.
- `join_order` explores connected left-deep inner joins over at most eight relations. It stores the cheapest path per subset, multiplying estimated row counts by the selectivity of each newly connected edge. The objective sums intermediate cardinalities including the starting scan. For n relations and m edges, time is O(2ⁿ n (n + m)) and space is O(2ⁿ n). Independent selectivities are an approximation. This experiment neither rewrites SQL nor predicts elapsed time.

## Reproduce the contention trials

With QueryLens and psutil installed, run `python scripts/concurrency.py` from the repository root. This regenerates six JSON files under `results/concurrency/`. Each uses an independent temporary snapshot of the same 10,000-order fixture. The script alternates trial order across one, two and four workers. Each worker warms up three times, waits at a barrier and runs 100 operations using a seeded random stream with a 50% write probability. Each owns disjoint order IDs, so concurrent connections share SQLite writer locks while individual values remain predictable.

Statement samples time UPDATE inside a savepoint, excluding validation and rollback. Commit samples include BEGIN IMMEDIATE, UPDATE and COMMIT with WAL and synchronous FULL. Warm-up writes always roll back. Each read and increment is checked and the sampled key range is compared against the expected final state. The two write modes measure different units of work. These trials use primary-key lookups and increments on generated orders only.

Raw per-worker samples use milliseconds. Nearest-rank P95 and P99 require 20 and 100 samples respectively per operation type. Throughput includes validation and rollback during the measured loop. Process CPU percentage can exceed 100 on multiple cores or round to zero in short runs. Process RSS is sampled roughly every 10 ms and may miss brief peaks. Experiment duration includes setup and validation through the final state check. Repeat trials on target hardware before drawing capacity conclusions.
