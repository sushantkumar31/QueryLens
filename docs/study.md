# When does an index earn its space?

## When a promising index failed verification

The [library example](../examples/library.py) generates 10,000 books with an existing title index. The [workload](../examples/library.json) models 50 filtered lookups and two price changes per cycle. SQLite used the existing title index for the baseline lookup, which returns at most 20 rows. QueryLens measured all eight subsets of three additional candidates per seed, with a 200,000-byte budget, 100% write-overhead ceiling, three warm-ups and 31 samples per operation.

| Seed and measurements | Initial greedy proposal | Follow-up decision |
| --- | --- | --- |
| [42](../results/library-42/results.json) | Keep the baseline | No candidate to verify |
| [43](../results/library-43/results.json) | Keep the baseline | No candidate to verify |
| [44](../results/library-44/results.json) | Index price, estimated 3.27% savings | Inconclusive, keep the baseline |

On seed 44, the four fresh comparisons produced a paired bootstrap 95% interval of **−32.48% to −2.00%** for improvement. Negative savings indicate a slowdown. The three-of-four acceptance rule rejected the proposal. Four pairs provide limited precision, so this result supports withholding the index on this run. It cannot establish that a price index always hurts.

To reproduce, run the [README commands](../README.md#benchmark-your-own-sqlite-database) with a different seed and fresh paths for each study.

## Original e-commerce study

The mixed workload asks for recent paid orders 40 times per cycle. It also counts customer orders, aggregates a date range, joins items, evaluates a subquery and models 60 writes. Optimizing the most frequent read alone led to an oversized configuration.

## Recorded experiments

Seed 42, SQLite 3.49.1, Python 3.12.10 on Windows. Each statement had three warm-ups and 31 measured repetitions on isolated in-memory SQLite copies. The storage budget was 200,000 bytes and the write overhead ceiling was 100%. Times below are medians for customer 1. Savings are modeled from frequency-weighted medians.

| Experiment | Observation |
|---|---|
| E01 · No index vs single | For 10k uniform orders, the recent-orders query went from 457.2 µs to 8.8 µs with orders(customer_id). |
| E02 · Composite | Adding status and order_date to that key brought it to 2.8 µs. The composite required 262,144 bytes, exceeding the budget. |
| E03 · Scale | At 100k uniform orders, the same query went from 5,444.1 µs to 19.6 µs with the customer index. No candidate fit the budget. |
| E04 · Skew | At 10k skewed orders the customer index took 364.1 µs versus 652.1 µs without it. The hot customer has more matching rows to process. |
| E05 · Workload | On skewed data the read profile saved 31.86% with the customer index. The write profile selected nothing. That index raised observed weighted write cost by 29.3%. |
| E06 · Storage | Removing the storage cap changed modeled mixed savings from 47.72% to 88.30% on 10k uniform orders. The larger configuration occupied 610,304 extra bytes. |
| E07 · Naive | Indexing all four filtered columns saved 33.14% on that workload and used 528,384 bytes. Greedy saved 47.72% using 106,496 bytes. |
| E08 · Exhaustive | Greedy and exhaustive selection both chose orders(customer_id) for the constrained mixed workload. All 64 subsets of six candidates were measured. This tight budget limits the number of feasible combinations. |

## Negative evidence

The order_date index alone increased recent-orders latency from 457.2 to 4,553.8 µs on 10k uniform rows. Inspect the trial plans before interpreting any SCAN as a problem. Filtering while scanning an index in sort order can still require visiting many rows.

The customer index showed a surprising 34% drop in weighted write time on the uniform run. Treat that as noise-sensitive. Fixed trial order, short statements, background activity and one sample series per configuration can bias results. An earlier disk trial overlapped part of the study. The benchmark excludes durable commits, concurrent transactions, index build time and cold starts. Profiles reweight shared measurements, so these are estimates of repeated cycles. Do not extrapolate to production throughput. Repeat across independent randomized runs before deployment.

Inspect the raw [10k uniform](../results/10000-uniform/results.json), [10k skewed](../results/10000-skew/results.json) and [100k uniform](../results/100000-uniform/results.json) records for verification.
