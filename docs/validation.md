# Release validation · QueryLens 2.2

Run `python scripts/validate.py reports/fresh` from an installed checkout. The script generates four fresh databases, runs each study sequentially and compares source bytes before and after. All four checks passed. Each JSON file includes all measured configurations, raw timing series and host details. Within verification pairs, raw_ns contains baseline then candidate regardless of execution order.

## Results

Each entry is percentage savings relative to the original schema (0%). Negative numbers mean slower. The four strategy columns show the estimated mixed cycle before paired verification. Naive and busiest-read comparisons can violate limits.

| Orders, distribution, seed | Byte budget | Trials | Naive | Busiest read | Greedy | Exhaustive | Mixed pairs passed |
|---|---:|---:|---:|---:|---:|---:|---:|
| [10k uniform 42](../results/v22-10000-42/results.json) | 200,000 | 64 | 41.8 | 60.2 | 54.6 | 54.6 | 6/6 |
| [10k skew 43](../results/v22-10000-43/results.json) | 200,000 | 64 | 15.4 | 61.7 | 37.6 | 37.6 | 6/6 |
| [10k uniform 44](../results/v22-10000-44/results.json) | 600,000 | 64 | 47.1 | 65.0 | 88.2 | 88.2 | 6/6 |
| [100k uniform 42](../results/v22-100000-42/results.json) | 200,000 | 21 | 59.4 | 77.8 | 0 | Skipped | No proposal |

| Dataset | Read-heavy greedy | Mixed greedy | Write-heavy greedy |
|---|---|---|---|
| 10k uniform 42 | 56.4% accepted | 54.6% accepted | No change |
| 10k skew 43 | 38.7% inconclusive (3/6) | 37.6% accepted | No change |
| 10k uniform 44 | 90.6% accepted | 88.2% accepted | 3.6% inconclusive (0/6) |
| 100k uniform 42 | No change | No change | No change |

All three profiles reweight each study's timing series. They do not represent independent traffic replays. The three small studies enumerated every subset of six candidates. Agreement on these examples does not establish general optimality. The 100k study used a partial search. No additional candidate fit that budget. Its storage-uncapped mixed proposal saved an estimated 93.3% before verification.

The seed-42 small study proposed orders(customer_id). Its 104 KiB cost fit the budget. Estimated mixed cycle time fell from 45.27 to 20.56 ms, while weighted write time rose 20.0%. The six separate pairs had a median gain of 60.2%. Their bootstrap interval for improvement from median costs was 59.4% to 61.3%.

The seed-44 write-heavy proposal illustrates selection noise. Its six follow-up pairs had a median change of −19.1% in savings and an interval from −34.8% to −7.9%. Naive indexing slowed the skewed write-heavy cycle by 153.6%.

## Interpretation

The studies use 31 samples after three warm-ups, a 100% write-overhead ceiling and six alternating pairs per proposal. Paired checks require five successful improvements plus the resource and interval checks. They address repeatability within this environment. A small number of correlated observations can yield overconfident intervals. Background development and testing overlapped some runs. Timing excludes commits and index builds. Seeds and settings vary together, so cross-row differences do not isolate one causal factor. See the original [study](study.md) for historical comparisons.
