<!-- Generated from docs/REQUIREMENTS_MATRIX.md. Maintain the canonical source in docs/. -->
# Acceptance ledger

Statuses describe the scope in each row. A local pass does not certify deployment. Paths to modules are relative to src/querylens.

|Spec|Starting point|Capability or remaining gap|Implementation|Verification|Status|Evidence|
|---|---|---|---|---|---|---|
|1–3, 27–28, 32–33|v2.2 checkout|Audit, local-only development and checkpoints|AGENTS.md, docs|Git inspection and baseline|Verified|PROGRESS.md, EXPERIMENTS.md|
|4–6, 26|CLI and local viewer|Optional service, training and retrieval boundaries|pyproject.toml, api.py, jobs.py|Wheel install and both asset trees|Tested|FINAL_AUDIT.md|
|7|SQLite only|SQLite and PostgreSQL schema, catalog, constraints, reads, plans|adapters.py|Live SQLite and PostgreSQL 17.12|Verified|DATABASE.md and test_data_platform.py|
|7|No service state|Application schema, sessions, rollback and migrations|persistence.py, migrations|Alembic parity, concurrent access|Tested|11 live data checks|
|8|Index-oriented SQLGlot parsing|Normalization, duplicates, dependencies, diagnostics|analysis.py|SQL fixtures, quoted aliases and nesting|Tested|test_analysis_platform.py|
|9|Isolated statements|1/2/4 worker commit and rollback trials, resource estimates|experiments.py|Six recorded runs and state checks|Tested|results/concurrency|
|9, 24|Historical SQLite studies|Two sizes, seeds and distributions in PostgreSQL|scripts/postgres_experiment.py|Paired statements, aggregate oracle, rollback|Verified|results/postgres/paired.json|
|9, 24|No PostgreSQL jobs|PostgreSQL durable and concurrent studies and generic optimizer integration remain open|adapters.py, api.py|Require disposable clone protocol|Planned|KNOWN_ISSUES.md|
|10|Heuristic, frequent read, greedy and exhaustive|Budgeted search, verification and measured Pareto trade-offs|recommender.py, monitoring.py|Budget and dominance fixtures|Tested|results/strategies.json|
|10, 12|Bounded configuration enumeration|Independent-benefit knapsack would ignore index interactions|recommender.py|Compare measured whole sets|Not applicable|DECISIONS.md|
|11–12|Limited plan text|BFS, DFS, connected left-deep DP, snapshot equivalence for a redundant conjunct|analysis.py|Oracle and edge cases|Tested|ANALYSIS.md|
|11|No general rewrite system|Sort elimination and subquery or join rewrites lack proof rules|analysis.py|Require duplicate, NULL and order fixtures|Planned|KNOWN_ISSUES.md|
|12, 19|Comparisons|Heap shortlist, rolling grouped prefix sums, queue and locking|predictive.py, monitoring.py, jobs.py|Rollover, timeout, recovery and pressure tests|Tested|test_monitoring.py, test_service.py|
|13|Python|No measured native search bottleneck|benchmark.py|Profile 1,000 orders|Not applicable|EXPERIMENTS.md|
|14|No predictive model|Six models, scaling, tuning, K-means, PCA and linear contributions|ml_training.py, scripts/profile_features.py|Grouped refit, feature and split checks|Tested|results/ml, results/train-features.json|
|15|Greedy|Rank then measure on synthetic and custom inputs|ml_study.py, predictive.py|Compare against measured strategies and zero budget|Tested|test_predictive.py, CASE_STUDY.md|
|16|No retrieval|Schema, docs, plans, experiments and regressions with citations and abstention|assistant.py|Six questions plus native vector parity|Tested|results/retrieval.json and faiss.json|
|16|No provider|Constrained local selector. Ollama daemon not tested|assistant.py, scripts/audit_assistant.py|Real CPU inference, 1/5 correct selections|Tested|results/audit/assistant.json|
|17–18|Local dashboard server|FastAPI, JWT, hashes, permissions, jobs, rate limits, audit|api.py, security.py, jobs.py|Auth, job and ownership integration tests|Tested|test_service.py|
|18–19|Single laptop|External security review, multi-node scheduling and failover outstanding|deployment|Threat review only|Planned|SECURITY_REVIEW.md, DECISIONS.md|
|20|Static demo and synthetic viewer|Eight console views, export, charts, plan and prediction|console|Edge smoke at desktop and mobile widths|Tested|scripts/console_smoke.cjs and console*.png|
|21|Core CI and Pages|Containers, volumes, proxy, role separation and checks|compose.yaml, deployment|Image, grants, job and restart through Nginx passed|Tested|FINAL_AUDIT.md|
|21|Python OS matrix|Platform CI and PostgreSQL service added|.github/workflows/tests.yml|Run 51301259003 on a92cdbc including Pages|Verified|FINAL_AUDIT.md|
|22|No lifecycle|Local MLflow, digest registry, validation gate, rollback, error and input monitoring|ml.py, ml_training.py, api.py|Refit, corrupt artifacts, drift and rollback|Tested|ML.md, test_ml_platform.py|
|23–25|60 tests|Broader coverage, CPU-only checks, audit, pressure and limits|tests, requirements-platform.txt|Local validation|Tested|results/coverage.txt, FINAL_AUDIT.md|
|29–31|v2.2 documentation|Architecture, deployment, API, case study, screenshots, wheel and limitations|docs, README, dist/preview|Local wheel smoke and static build|Tested|FINAL_AUDIT.md|
|30–31|Stable legacy version|Production acceptance and stable release still pending|docs/KNOWN_ISSUES.md|Recovery, production load and external security review outstanding|Blocked|PROGRESS.md|

## Local extension checks

| Capability | Implementation | Evidence |
|---|---|---|
| Independent read snapshots and per-engine flags | adapters.py, benchmark.py | test_data_platform.py, PostgreSQL 17.12 |
| Five selectable verification strategies | cli.py, study.py, recommender.py | test_predictive.py and results/local-check |
| Direct optional CPU selector and MLflow candidate registration | assistant.py, ml_training.py | FINAL_AUDIT.md local recheck |
| CI quality gates and Compose smoke | tests.yml | Workflow edited locally. Remote execution pending |
