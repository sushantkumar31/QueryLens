<!-- Generated from docs/FINAL_AUDIT.md. Maintain the canonical source in docs/. -->
# Engineering audit · QueryLens 3.0.0.dev0

**Disposition: development preview with a public static demo.** The audited branch starts at 9ef7317, the public main and v2.2.0 commit at inspection. The existing v1.1.0, v2.0.0, v2.1.0 and v2.2.0 tags remain unchanged. No release or deployment is implied by this report.

The [requirements matrix](docs/REQUIREMENTS_MATRIX.md) groups the master specification by module. This report supersedes earlier local check counts where a fresh check is recorded. [Raw measurements and reproduction instructions](results/audit/README.md) are stored separately from the historical studies.

## Independent checks

The rebuilt development wheel installed into a clean environment and passed three API tests in 4.46 seconds. Its SHA-256 was `40f0547c6a7b757038e5b0df99fef5096449d7084e76078b9eca139726207665`. The clean environment emitted one Starlette test-client deprecation warning. A redacted Gitleaks scan also passed on the proposed change set. The staged inventory excluded model weights, environment files, private SQLite files, test workspaces and keys. Every content-addressed dataset and model matched its filename digest in the Git index.

|Area|Executed result|Boundary|
|---|---|---|
|Default suite|96 passed, 1 skipped in 37.03 s. [90% statement coverage](results/audit/coverage.txt) in a second run.|The skip at test_data_platform.py requires QUERYLENS_TEST_POSTGRES.|
|PostgreSQL suite|97 passed in 24.86 s on an isolated PostgreSQL 17.12 cluster. [91% coverage](results/audit/live-coverage.txt), 203 of 2,301 statements missed.|Temporary login and loopback server. No dependency on a production database.|
|Application state|Alembic upgrade and check, separate application and source databases, SELECT-only schema and parameterized plan, queued SQLite job and report retrieval all passed.|Metadata and workload sources have different roles. PostgreSQL benchmarking is a separate experiment.|
|Browser|Headless Edge completed login, schema discovery, SQL inspection, synthetic and custom workloads, prediction, verification, export, monitoring and cited evidence. Eight views checked at 375 px.|Automation does not establish screen reader compatibility or broad browser support.|
|Recruiter demo|All ten recorded studies listed. Profiles, plans, lab, compatible history, export dialog and 390 px width passed.|Static synthetic data only. The API stays private.|
|Docker|Docker Desktop engine 29.7.2 started. Built the image and executed the CLI in a container. Ran a fresh Compose project with PostgreSQL, migration, API and Nginx over loopback port 8080.|Validated health, unauthorized rejection, login, schema, benchmark, report, negative CREATE and DELETE privilege checks and identical report after API restart. Test containers stopped. Volumes preserved. No host restart, failover, TLS or sustained-load validation.|
|Code and packages|Ruff passed. Scoped mypy passed on 24 modules. pip check passed. Pinned platform and ML lists had no reported advisory in pip-audit.|Imports skipped for mypy. Direct ML constraints are not the complete transitive environment. Images and native model libraries require separate assessment.|
|History and security|No Gitleaks findings in 20 pre-upgrade commits. No historical paths matching private database or key extensions. Fixed CI and test credential constants were replaced with random per-run values.|See [security review](docs/SECURITY_REVIEW.md). Automated scanning cannot prove the absence of every secret.|
|Remote CI|[GitHub Actions run 51301259003](https://github.com/sushantkumar31/QueryLens/actions/runs/51301259003) passed on a92cdbc. Six OS and Python combinations, platform and Pages succeeded.|The release job was skipped because this was a main push without a version tag.|

## What reproduced

The four original release snapshots matched the regenerated SHA-256 values. The validator checked source bytes before and after each study. The 10,000-order cases measured 64 configurations each and the 100,000-order case measured 21. That is 213 measured configurations across four studies, excluding verification pairs.

|Orders and seed|Original mixed|Fresh mixed|Fresh read|Fresh write|
|---|---|---|---|---|
|10,000 · 42|Accepted|Inconclusive|Inconclusive|No candidate|
|10,000 · 43|Accepted|Accepted|Accepted|No candidate|
|10,000 · 44|Accepted|Accepted|Inconclusive|No candidate|
|100,000 · 42|No candidate|No candidate|No candidate|No candidate|

The 1,000-order demonstration with seven repeats and a 20,000-byte budget accepted the mixed and read proposals and selected no write proposal. The earlier profiled study was inconclusive. Profiling and background activity affect latency. The six SQLite contention reruns covered one, two and four workers. Measured statement throughput fell from 25,761 to 8,583 operations/s between one and four workers. Durable-mode throughput rose from 2,769 to 3,994 operations/s in this trial. These measurements concern different transaction boundaries.

PostgreSQL replay covered eight cases and 768 timed statements. On 20,000 uniform rows with seed 13, read time improved 72.6% (95% interval 60.7–76.4%) and the insert batch slowed 47.7%. The original estimates were 76.4% and 40.8%. All eight replayed write-heavy point estimates were negative. These are temporary-table statement costs, excluding production commits, replication and contention.

## Model audit

The archived dataset digest matched. All six validation-selected fits reproduced held-out MAE, RMSE and R² within relative tolerance 1e-8. The new dataset was independently collected with the same generator. Neither audit candidate was promoted.

|Model|Replay MAE, ms|Replay R²|Fresh MAE, ms|Fresh R²|
|---|---:|---:|---:|---:|
|Median|1.388|-0.477|0.112|-0.677|
|Linear|1.188|0.059|0.070|0.599|
|Ridge|1.184|0.029|0.072|0.382|
|Decision tree|1.077|-0.008|0.037|0.812|
|Random forest|1.118|-0.072|0.016|0.967|
|Gradient boosting|1.168|-0.068|0.059|0.648|

The split contained 198 training, 20 validation and 20 test observations. Snapshot IDs, template IDs and physical configuration labels were pairwise disjoint in both datasets. Tests deliberately inject overlaps. Preprocessing fit only training rows. Selection used validation MAE. The input feature names exclude measured latency. The generator nevertheless shares structural patterns, distributions and query shapes. There is one held-out database family with correlated observations. Identifier checks cannot establish independence from every structurally related query.

|Fresh search|Configurations timed|Search ms|Final weighted ms|Index bytes|Write change|
|---|---:|---:|---:|---:|---:|
|Heuristic|2|45|8.31|69,632|−13.0%|
|Greedy|8|139|8.51|69,632|+21.1%|
|Bounded exhaustive|11|190|7.77|69,632|+15.8%|
|ML shortlist|4|122|13.72|163,840|+4.6%|

All four choices passed paired verification in the fresh run. The ML method timed fewer configurations but still built eleven plans and delivered worse measured latency. In the archived-data replay it proposed no candidate. No superiority or optimality claim is supported.

## Assistant audit

A real SmolLM2 135M Q4_K_M model ran locally with two CPU threads using llama.cpp through the validation adapter. Five supported questions produced five constrained model responses with no fallback. Only **one of five** selected the expected citation. The unsupported question abstained before inference. Every returned answer was copied from its cited evidence, which prevented novel text without ensuring relevance. Model calls took 1.04–2.16 seconds with about 246 MiB resident process memory at the end. The earlier retrieval-only fixture found the expected source in the top three for five of five supported questions. Different list lengths make this an unsuitable head-to-head accuracy comparison. Keep the model disabled by default. The actual Ollama daemon, general semantic understanding, SQL-generation accuracy and broader adversarial performance remain unverified.

## Acceptance limits

The [known issues](docs/KNOWN_ISSUES.md) govern deployment. A single trusted operator, local network boundary, one scheduler, small synthetic datasets, limited rewrites and manual model promotion remain explicit assumptions. No general PostgreSQL index recommender, arbitrary SQL sandbox, independent penetration test, high-availability deployment or production workload validation was demonstrated. Before a production release, validate recovery and workload limits and complete an independent security review.

## Local build recheck

On 26 December 2026, the Windows Python 3.12 checkout used a disposable loopback PostgreSQL 17.12 cluster with password authentication and 8 MiB shared buffers. The cluster was stopped after testing. This evidence applies to the local files, independently of any earlier GitHub run.

| Check | Observed outcome |
|---|---|
| python -m pytest -q | 105 passed in 34.49 seconds, zero skips |
| python -m coverage run --source=querylens -m pytest -q | 105 passed in 47.12 seconds. 2,366 statements, 220 missed, 91% displayed. The 90% gate passed |
| python scripts/site.py | Exit 0, ten catalog entries |
| ruff check src tests scripts migrations | All checks passed |
| python -m mypy --ignore-missing-imports --follow-imports=skip src/querylens | No issues in 24 source files. This is scoped checking |
| CLI | generate, run, strict self-compare at 15% and report all exited 0. The loopback serve endpoint returned HTTP 200 |
| Git history | Gitleaks scanned 21 commits with no findings |
| Docker (initial attempt, resolved below) | Compose config exited 0. The isolated up/build was stopped after Windows ran out of commit memory. The daemon pipe was unavailable on cleanup. No container runtime success is claimed |
| Packaging | pip wheel with no dependencies and no build isolation produced querylens-3.0.0.dev0-py3-none-any.whl |
| MLflow | Replayed six models from the archived 238 rows. Local run 9c16b115a5474d4ca6dee16a48dde6fe registered querylens-ridge version 1. No promotion |
| llama.cpp | The compatible CPU adapter selected the expected citation for one of five supported questions. The unsupported question abstained. Every answer was grounded in the supplied excerpts or abstention |

The [CLI report](results/local-check/results.json) used a generated seed-42 database, 1,000 orders, a 20,000-byte limit, seven repeats, all profiles, exhaustive comparison and the bundled model registry. The source SHA-256 was unchanged. These smoke timings overlapped other checks. See [the case study](docs/CASE_STUDY.md) for the decision. No fresh remote CI, external deployment, full browser automation, cross-OS matrix, disaster recovery or production load test was performed.

## Docker release recheck · 26 December 2026

**Passed.** On Docker Engine 29.7.2 and Compose v5.5.1, `python scripts/audit_compose.py` exited 0. The script used project `qlcheck74a174a62d`, process-only credentials and COMPOSE_PARALLEL_LIMIT=1. Before running, Docker listed no containers, volumes or networks for the earlier project `qlcheck3181bb3bb8`.

| Command | Exit | Evidence |
|---|---:|---|
| `docker compose config --quiet` | 0 | Compose accepted the configuration. |
| `docker compose build api` | 0 | Built one application image. |
| `docker tag qlcheck74a174a62d-api qlcheck74a174a62d-migrate` | 0 | Reused the image for the identical migration build context. |
| `docker compose up -d` | 0 | Database initialization and the migration completed before the API started. |
| `docker compose ps` | 0 | API and database healthy, Nginx running on 127.0.0.1:8080. |
| `docker compose restart api` | 0 | Health recovered. The same JWT retrieved the identical parsed report after restart. |
| `docker compose down -v --remove-orphans` | 0 | Removed four containers, two named volumes and the project network. Three label-filtered Docker listings confirmed zero residual containers, volumes or networks. |

Through Nginx, health succeeded, anonymous job access returned HTTP 401, and the authenticated demo schema contained five tables. Benchmark `ed7907e94f50475d880e429db4248e71` completed with three repeats and zero storage budget. Its report contained verification data. The PostgreSQL privilege check confirmed the application role lacked CREATE on public and DELETE on jobs. This check covers API restart persistence. Backup restoration, failover and sustained traffic remain untested.

After teardown, `python -m pytest -q` passed 105 tests in 60.09 seconds on a disposable PostgreSQL 17.12 cluster with zero skips. The cluster shut down cleanly. `ruff check` and `python scripts/site.py` exited 0 with ten catalog entries. Coverage was not rerun in this pass. The 91% figure belongs to the earlier local build. Remote CI, publication and production deployment were not performed.
