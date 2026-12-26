<!-- Generated from docs/PROGRESS.md. Maintain the canonical source in docs/. -->
# Engineering log
0. Audited 9ef7317 on main. Windows Python 3.12.10, 60 tests passed in 11.85 s. Statement coverage 93% (62 missed of 931). Existing local CLI and static dashboard work. No authenticated service, cross-engine schema API or predictive search at baseline.
1. Added optional platform modules alongside the offline CLI.
2. SQLite and a disposable PostgreSQL 17.12 instance passed 11 data checks including migration parity.
3–4. SQL diagnostics, plan traversal, rewrite checks and contention experiments passed 14 tests.
5. Service tests exercised a real subprocess, permissions, rate limits, retries, cancellation and timeout.
6–7. Four ML checks passed. Recorded the held-out comparison and local MLflow run in docs/ML.md.
8. Deferred native code after profiling.
9. Six retrieval fixtures passed including abstention.
10. Edge passed generated and custom submissions, plans, export, prediction, evidence and mobile width checks. See the three console screenshots.
11. Compose config passed. Local MLflow run 2023847cd89f40aaae8ead1096c8bea6 recorded the training evaluation. PostgreSQL-backed TestClient integration passed with a separate SELECT-only source.
12. Full local run passed 96 tests, with one live PostgreSQL check skipped and covered separately. Statement coverage reached 90%. See platform-validation.md for exact scope.
13. Built a local 3.0.0.dev0 wheel. Reviewed the validation matrix and negative experiments. No remote changes or stable tag.

## Finalization audit

The default suite reproduced 96 passes and a PostgreSQL skip. With a temporary PostgreSQL source all 97 passed with 91% coverage. Both browser suites passed. Docker Desktop started and the full local Compose test passed. Replayed six model families and measured fresh datasets. The optional tiny selector chose the right evidence for only 1/5 supported questions. See [audit](docs/FINAL_AUDIT.md).

## Preview published

[PR #1](https://github.com/sushantkumar31/QueryLens/pull/1) merged 9ef1cee into main as a92cdbc. In [GitHub Actions run 51301259003](https://github.com/sushantkumar31/QueryLens/actions/runs/51301259003), all six CLI jobs, platform and Pages passed. The release job was skipped on this untagged push.

The Windows recheck used the repository virtual environment. The default interpreter lacked pytest and QueryLens. The suite passed 96 tests and skipped the live PostgreSQL case because no test source was configured. Ruff and the static build passed. Docker, browser automation and model training were not repeated in this cleanup.

## Next checkpoint

Exercise backup and restore on disposable metadata before evaluating production deployment. Keep one scheduler per database.

## Phase map

| Phases | Delivered work | Evidence |
|---|---|---|
| 1–2 | AST and graph analysis, join DP, prefix sums, heap ranking, bounded subsets and dominance | analysis.py, monitoring.py, predictive.py, recommender.py and their tests |
| 3–4 | Git workflow, schema reflection, migrations, transaction isolation, plan inspection | tests.yml, DATABASE.md and test_data_platform.py |
| 5–6 | Benchmark children, concurrency and authenticated job service | jobs.py, experiments.py, test_service.py |
| 7–8 | Weighted costs, paired verification, statistics, feature analysis and split checks | CASE_STUDY.md and ML.md |
| 9–10 | Six estimators, CPU retrieval, abstention and constrained citation selection | ml_training.py, assistant.py and FINAL_AUDIT.md |
| 11–12 | Docker, Nginx, CI, wheel and Pages | compose.yaml and .github/workflows/tests.yml. Serial Docker smoke passed on 26 December 2026. See FINAL_AUDIT.md |
| 13–14 | Local MLflow registration, manual lifecycle, quality gates and STAR case | ML.md, FINAL_AUDIT.md and CASE_STUDY.md |

Next test backup restoration on disposable metadata. No stable release or production deployment was made during this pass.
