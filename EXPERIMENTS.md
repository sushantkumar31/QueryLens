<!-- Generated from docs/EXPERIMENTS.md. Maintain the canonical source in docs/. -->
# Measurements
On Windows Python 3.12.10 at 9ef7317, run the following with reports and dist writable.

    python -m querylens.cli generate reports/platform-base.db --orders 1000
    python -m cProfile -o dist/base.prof -m querylens.cli run reports/platform-base.db reports/platform-base --repeats 7 --budget 20000 --suite

The synthetic profile took 6.127 s overall. Of 4.596 s in study, 3.182 s went to 53 fresh benchmark calls. All profiles were inconclusive. Mixed, read and write improvement intervals in percent were [1.60,37.03], [44.25,50.70] and [-78.42,8.51]. Profiling distorts timings. These are diagnostic results only.

The [baseline report](results/profile-baseline.json) contains raw statement samples. The [independent live ranking example](results/predictive/results.json) used the same 1,000-order input with no profiler. To repeat from a checkout, use fresh output paths.

```sh
querylens run reports/platform-base.db reports/prediction --repeats 3 --model-registry results/ml
python scripts/search_comparison.py > reports/strategies.json
python scripts/profile_features.py > reports/train-features.json
python scripts/evaluate_assistant.py > reports/retrieval.json
```

The [four-axis replay](results/strategies.json) keeps read latency, write regression, index size and search time separate. All four methods were nondominated in that replay. The fastest search was the heuristic. The accepted ML configuration used 163,840 bytes and its weighted read time was 19.747 ms. Timing variation caused other methods to fail verification. See [case study](docs/CASE_STUDY.md).

The [training profile](results/train-features.json) uses pandas on 198 training rows only. The median measured latency was 48,850 ns and the mean was 328,412 ns. The skew helps explain why MAE and squared-error rankings differ.

The [default retrieval](results/retrieval.json) and [FAISS run](results/faiss.json) each retrieved all five expected sources in the first three results and abstained on the sixth question. Reproduce the latter with QL_VECTORS=faiss and the vectors extra. Grounding checks exact excerpt membership. Peak traced Python allocations include lazy imports but exclude native allocations. No generative accuracy or SQL-generation metric can be inferred from this tiny fixture. The model never authors executable SQL.

See [database trials](docs/DATABASE.md), [contention runs](docs/ANALYSIS.md), [dataset and model replay](docs/ML.md) and [validation](docs/platform-validation.md).

## Local CLI verification

Run the first README example with `--strategy greedy --exhaustive --model-registry results/ml` in place of `--strategy exhaustive` to repeat the [local study](results/local-check/results.json). Compare trial sets and source hashes before interpreting timings. See CASE_STUDY.md for the rejected mixed profile and the recorded write-limit violation.
