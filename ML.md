<!-- Generated from docs/ML.md. Maintain the canonical source in docs/. -->
# SQLite prediction and measured search

## Live SQLite ranking

From the checkout add `--model-registry results/ml` to a normal run or select **Also verify ML shortlist** in the console. The model scores the baseline, all singleton candidates and at most the first 16 lexicographic pairs on a frozen database up to 64 MiB. It estimates rows from the largest referenced table, uses distinct counts for simple equalities up to 100,000 rows, approximates writes as one affected row and defaults to full selectivity otherwise. Skew, joins and broad updates can produce large errors. The planner uses real EXPLAIN output with temporary indexes. The best three predicted nonempty sets are measured, checked against both limits and the best feasible choice goes through fresh paired verification. The ordinary greedy study still runs, sharing cached measurements. Search time excludes initial baseline measurement and follow-up verification. The standalone strategy comparison below uses independent labs and includes baseline setup. Do not mix these timings.

## Reproduce

From a checkout, use Python 3.11+ with the optional training and tracking dependencies. For the Windows Python 3.12 versions used in the recorded evaluation, add `-c requirements-ml.txt -c requirements-platform.txt` to the install command. These are version constraints, not a full transitive lock for optional experiments.

```sh
python -m pip install -e ".[ml,tracking]"
python scripts/train.py --root reports/ml
python scripts/train.py --root reports/replay --no-tracking --replay results/ml/3d100868fd5c28488e1ae91029f2981ff66703f9ed5eb96799b82c5c0771059f.json
```

The first command after installation generates fresh fixtures, trains, benchmarks and logs parameters, metrics and evaluation JSON to the local MLflow experiment `querylens-transfer` using `reports/mlflow.db`. With only the ml extra, pass `--no-tracking`. Replay refits from the archived sample medians and reruns search on a new database. Timing depends on hardware, software and competing workloads.

## Evidence and boundaries

The [recorded evaluation](results/ml/evaluation.json) links a dataset and a JSON Ridge model by SHA-256. The dataset contains five measured SQLite samples per observation after one warm-up. Each observation describes one operation on one snapshot with one index configuration. The fixtures use seeded uniform synthetic data. Training uses sales at three sizes (198 observations), validation uses events (20) and test uses books (20). A separate trips fixture exercises search. Split checks reject shared snapshot, template or physical configuration IDs. The empty configuration only appears in training for regression. Distinct schemas share query shapes and distributions by design. Related observations within a split are correlated. This small transfer test cannot demonstrate accuracy on arbitrary production data.

Features include row and distinct counts, predicate selectivity from a separate count, plan scans and searches, estimated rows visited, covering and sort flags, joins, predicate count, workload frequency, write indicator, index count and key width. These extractors target the generated SQL. Selectivity counts are precomputed once per fixture, outside search timing. The feature pipeline rejects invalid targets, imputes missing numeric values with training medians, drops constants and scales the remaining columns. Categorical flags use binary indicators. K-means groups training operations by standardized features. PCA reports variance fractions for exploratory analysis. Neither feeds the target to a predictor.

The six model families share these features. Validation MAE selects settings within each family. Ridge is designated in advance for transparent serving and prioritization. The small sample provides little justification for a second boosting library. Reports include held-out MAE, RMSE, R², absolute error quantiles (50/90/95/100%), fit time, traced Python allocation peak during fit (native memory excluded), and batch prediction time per row excluding preprocessing. Ridge contributions are standardized feature values times their coefficients, in ns. Add the intercept and floor at 1 ns. Global importance uses absolute standardized coefficients. Correlated features limit causal interpretation.

Ridge improved test MAE from 1.388 ms to 1.184 ms, with R² around 0.03. The tree had lower MAE. Test data contained only two templates. Treat these as exploratory results.

## Search experiment

All strategies benchmark real trials through Lab. The heuristic checks the first frequent equality key. Greedy tries singletons then pairs extending the winner. Bounded exhaustive search checks all 11 sets of up to two of four indexes. ML ranks by summed frequency-weighted predictions and benchmarks the three best nonempty configurations plus baseline. It builds and analyzes indexes for all 11 plans on disposable copies. Search time includes this expense. Evaluation counts include cached distinct benchmark configurations and exclude planning, alternating verification and final independent measurements.

Candidates must fit 256 KiB and at most 100% write regression. The standard four-pair verification can reject a winner. The final reported weighted workload time, index bytes and write change come from fresh trials of the accepted configuration and baseline. If verification fails, both runs use the baseline and write differences reflect timing noise. Prediction error is absolute weighted error on the final configuration.

In the recorded run ML used four evaluations versus eleven and took about 1.14 s versus 2.65 s. Both returned the baseline after verification. The heuristic and greedy methods retained indexes. This run illustrates reduced benchmark count alongside poor recommendation quality. It provides no general speed or optimality guarantee.

## Local release controls

Training registers a candidate. Inspect the report before changing an admin-owned registry. The bundled active model is a reviewed demonstration. Use an isolated directory for new runs.

```sh
python scripts/train.py --root reports/ml --promote MODEL_SHA256
python scripts/train.py --root reports/ml --monitor observations.json
python scripts/train.py --root reports/ml --rollback
```

Promotion requires a lower validation MAE than the training median predictor. Rollback requires a previous release. Serialize operator actions per registry. The active pointer is replaced atomically. The loader validates the digest and feature schema and consumes numeric JSON only. A checksum detects corruption but cannot authenticate an untrusted directory. Protect registry writes and validate provenance independently.

Monitoring accepts a JSON list with `features` and observed `actual_ns` like the examples in the evaluation. It reports the share of rows outside training bounds and flags MAE over 125% of validation MAE. These are screening signals. Investigate workload mix and timing noise before retraining. No alert changes the active model.

## Tracking boundary

With the tracking extra installed, training stores an evaluation and a data-only Ridge JSON artifact under the local MLflow run. The registered model `querylens-ridge` carries dataset and artifact digests. Registry versions represent training candidates. Explicit promotion and rollback operate on the local serving directory through the validation gate described above. The API never deserializes a Python model from MLflow. Use `--no-tracking` to train without MLflow.
