# QueryLens

QueryLens evaluates whether an index saves enough read time to justify its storage and write costs. The offline CLI runs SQLite benchmarks on private snapshots. The development console adds read-only SQLite and PostgreSQL inspection, queued SQLite studies, regression analysis and experimental ML ranking.

## Engineering console · 3.0 development preview

**Local verification** included 105 passing tests with PostgreSQL 17.12 and 91% statement coverage in the recorded coverage run.

**Docker smoke passed on 26 December 2026.** Run `python scripts/audit_compose.py` from the repository root with Docker Desktop running, the platform dependencies installed and port 8080 free. The script built the API once, reused it for migrations and tested the service through Nginx. Anonymous job access returned 401. JWT login succeeded, schema inspection returned five tables and the completed benchmark report matched after an API restart. Teardown left zero project containers, volumes or networks. See the [command results](docs/FINAL_AUDIT.md#docker-release-recheck--26-december-2026).

[GitHub Actions run 51301259003](https://github.com/sushantkumar31/QueryLens/actions/runs/51301259003) passed on Windows and Ubuntu and deployed the [read-only demo](https://sushantkumar31.github.io/QueryLens/). The authenticated console runs locally.

[Final audit](docs/FINAL_AUDIT.md) · [Reproduce the measurements](results/audit/README.md) · [Release notes](docs/release-3-preview.md) · [Resume bullets](docs/CASE_STUDY.md#evidence-backed-resume-bullets)

![Recorded SQLite study in the recruiter demo](docs/recruiter-demo.png)

To explore ten recorded studies locally, install the package and run `python scripts/site.py`, then `python -m http.server 8081 --bind 127.0.0.1 --directory dist/site`. Open [the recorded demo](http://127.0.0.1:8081). It uses synthetic results and requires no login. The live console below uses separate private state.

From this checkout on Python 3.11+ in a virtual environment, run the following in PowerShell 7.1 or newer. The first start creates an administrator in a private application database. Use a new password of 12–256 characters.

```powershell
python -m pip install -c requirements-platform.txt -e ".[platform,test]"
$env:QL_ADMIN_PASSWORD = Read-Host "Local bootstrap password" -MaskInput
python -m uvicorn querylens.api:create_app --factory --host 127.0.0.1 --no-access-log
```

Open [localhost](http://127.0.0.1:8000) and sign in as `admin`. Inspect the sample query in **Query explorer**. In **Benchmark lab**, enable the ML shortlist, start a study and open the completed job. **Experiments** exports the underlying measurements. The console runs on CPU without a language model. Use one server process. The recorded GitHub Pages demo remains read-only.

![Measured optimization results with storage and write costs](docs/console.png)

[Query plan](docs/console-plan.png) · [Model lab](docs/console-model.png) · [API and deployment](docs/PLATFORM.md) · [Security review](docs/SECURITY_REVIEW.md) · [Case study](docs/CASE_STUDY.md) · [Validation ledger](docs/REQUIREMENTS_MATRIX.md)

```mermaid
flowchart LR
    UI[Console] --> API[FastAPI and JWT]
    API --> S[Read-only schema and plans]
    API --> DB[(SQLite or PostgreSQL metadata)]
    DB --> Q[Single scheduler]
    Q --> P[Isolated Python process]
    P --> L[SQLite snapshot and benchmark engine]
    L --> M[Optional Ridge shortlist]
    M --> V[Paired verification]
    L --> V
    V --> DB
    API --> A[Cited evidence selector]
```

The stack combines SQLGlot, SQLAlchemy, Alembic, FastAPI and plain browser JavaScript. Optional training uses scikit-learn and NumPy, with pandas for data profiling and MLflow for tracking. See [training and replay](docs/ML.md), [migration and PostgreSQL experiments](docs/DATABASE.md), [concurrency and SQL analysis](docs/ANALYSIS.md) and [known limits](docs/KNOWN_ISSUES.md).

In the repeated PostgreSQL trial, a composite index improved reads by 72.6% on one 20,000-row fixture while slowing insert batches by 47.7%. All eight write-heavy estimates were negative. The ML shortlist timed four configurations versus eleven for exhaustive search but produced worse final weighted latency in the fresh comparison. The optional 135M language model selected the expected citation for just one of five supported questions. Leave local model selection disabled for normal use.

**[Explore the live demo](https://sushantkumar31.github.io/QueryLens/)** · [Download the latest release](https://github.com/sushantkumar31/QueryLens/releases/latest) · [Read the experiments](docs/study.md) · [See how it works](docs/engineering.md)

## Which indexes earn their space?

A faster lookup can make updates more expensive. QueryLens ranks index sets by marginal workload savings per byte, checks them against write and storage limits, then retests the proposal on fresh copies.

```mermaid
flowchart LR
    A[SQLite snapshot] --> B[Measure baseline]
    W[Weighted SQL] --> C[Schema-aware candidates]
    B --> D[Isolated trials]
    C --> D
    D --> E[Greedy search and Pareto frontier]
    E --> F[Paired checks]
    F --> G[CLI and reports]
```

**Release validation.** On [10,000 uniform orders, seed 42](results/v22-10000-42/results.json), the customer index cut estimated mixed cycle time from 45.27 to 20.56 ms (54.6%), used 104 KiB and raised weighted write cost by 20.0%. All six follow-ups passed. A separate write-heavy proposal failed all six checks. [See every study, including negative results](docs/validation.md).

## Earlier dashboard example

In [verified study B](results/verified-repeat/results.json), QueryLens measured **64 index configurations**. An index on `orders(customer_id)` reduced estimated mixed-workload time by **50.5%**, from 20.69 ms to 10.24 ms per cycle. It used 104 KiB and increased weighted write time by 26.77%. The index passed all four follow-up comparisons for the mixed workload. The write-heavy workload kept the baseline.

These figures come from one 10,000-order dataset. They use warm statement timings, exclude durable commits and vary by machine.

![QueryLens dashboard showing the mixed workload, strategy comparison and verified customer index](docs/dashboard.png)

## Try it

The **[browser demo](https://sushantkumar31.github.io/QueryLens/)** explores ten recorded studies. Change the budget in [Index lab](https://sushantkumar31.github.io/QueryLens/#Lab), inspect [query plans](https://sushantkumar31.github.io/QueryLens/#Plans), or compare verified studies A and B in [History](https://sushantkumar31.github.io/QueryLens/#History). The lab ranks measured configurations. Changing a filter doesn’t run SQL or verify a new recommendation.

For **fresh benchmarks**, use Python 3.11+ with SQLite 3.35+ in a virtual environment.

Install the stable 2.2 CLI directly from GitHub with `python -m pip install git+https://github.com/sushantkumar31/QueryLens.git@v2.2.0`, then run `querylens serve`.

For the 3.0 preview, from a cloned checkout, run

```sh
python -m pip install .
querylens serve
```

Open [127.0.0.1:8765](http://127.0.0.1:8765) and choose **New benchmark**. The local app accepts 100–100,000 generated orders and saves all three workload profiles under `reports/dashboard/`. Keep the server on loopback. Press Ctrl+C after the study finishes.

## Benchmark your own SQLite database

Try the [library workload](examples/library.json) against a fresh database of 10,000 books. The [three-seed case study](docs/study.md#when-a-promising-index-failed-verification) shows why a faster first measurement can be misleading.

```sh
python examples/library.py reports/library-42.db --seed 42
querylens run reports/library-42.db reports/library-42 --workload examples/library.json --exhaustive --repeats 31 --budget 200000
```

For your own database, adapt this JSON array to your schema and save it as `workload.json`.

```json
[
  {"id":"browse","sql":"SELECT title FROM books WHERE price < ? AND genre = ? ORDER BY title, isbn LIMIT 20","params":[25,"SF"],"frequency":50,"write":false},
  {"id":"adjust","sql":"UPDATE books SET price = price + ? WHERE isbn = ?","params":[1,42],"frequency":2,"write":true}
]
```

QueryLens inspects the live schema and existing indexes to skip redundant candidates and orders composite B-tree keys by equality, then range or join, then sort columns, as in `(genre, price, title)` above.

```sh
querylens run library.db reports/library --workload workload.json --budget 200000
```

Use unique IDs, positive integer frequencies and at least one SELECT. Bind positional parameters with an array or named parameters with a JSON object. Mark INSERT, UPDATE and DELETE operations with `"write":true`. Each operation runs independently. Writes are rolled back on isolated copies. With only reads, write overhead is reported as zero because no writes were measured.

The file defines one `custom` profile. Omit `--suite` and `--profile`. Use trusted files and deterministic statements with bounded results. SQL and bound values appear in the local reports. Existing indexes stay in the baseline. The development console also accepts JSON workloads for administrator-configured SQLite paths.

## Run a reproducible comparison

Use fresh database and report paths. The following commands measure all 64 subsets of six index candidates twice and flag query medians that increase by more than 15%.

```sh
querylens generate shop.db --orders 10000 --seed 42
querylens run shop.db reports/first --suite --exhaustive --budget 200000 --repeats 31
querylens run shop.db reports/second --suite --exhaustive --budget 200000 --repeats 31
querylens compare reports/first reports/second --strict --threshold 15
```

- **Budget** is additional storage in bytes. `--max-write` limits the percentage increase in weighted write time. Its default of 100 allows double the baseline cost.
- **Verification** alternates baseline and candidate order. Use `--verification-rounds 6` for six pairs (default four, even values 4–20). At least 75% must save more than 1%. All pairs must meet both resource limits. A negative lower 95% bootstrap bound blocks acceptance. [Details and assumptions](docs/engineering.md).
- **Comparison** exits with 0 for no flags, 1 for a regression and 2 for invalid input or incompatible runs. Strict mode also checks the recorded environment and configuration sets. Investigate timing noise before drawing conclusions.

Open `reports/first/index.html` for the report. Each run saves raw samples, SQL, parameters, execution plans and host details in `results.json`. Restore the HTML and CSV exports with `querylens report reports/first`.

## Trust model and limitations

Only run trusted files locally. The legacy `querylens serve` dashboard binds to loopback and accepts synthetic settings. Avoid sensitive values in shared reports. Use deterministic SQL, unique tie-breakers for limited results and bounded result sets. Main study timings exclude durable commits and concurrency. See [validation limits](docs/engineering.md) and the [mobile dashboard](docs/mobile.png).

## Development

Use trusted SQLite databases, workloads and reports only. Leave room for a snapshot, trial copy, indexes and journals.

| Task | Command |
| --- | --- |
| Install for development | `python -m pip install -e ".[test]"` |
| Measure statement coverage | `python -m coverage run --source=querylens -m pytest -q` then `python -m coverage report -m` |
| Reproduce the release matrix | `python scripts/validate.py reports/fresh` |
| Run tests | `python -m pytest -q` |
| Reproduce the original three dataset settings | `python scripts/study.py` |
| Build the demo from recorded JSON | `python scripts/site.py` |
| Preview the site on port 8000 | `python -m http.server 8000 --bind 127.0.0.1 --directory dist/site` |

The reproduction script requires a fresh `reports/reproduction/` path. Recorded results stay in [results/](results/). The [28-second walkthrough](docs/QueryLens.mp4) covers the original experiment. [GitHub Actions](https://github.com/sushantkumar31/QueryLens/actions) tests Windows and Ubuntu before deploying the demo.

## Maintenance

The GitHub installation above targets the stable 2.2 CLI. The development console requires this checkout. [Changelog](CHANGELOG.md) · [MIT license](LICENSE)

## Selecting the recommendation to verify

Use a fresh database and output directory for each example. The engine compares alternatives and retests the selected strategy on fresh snapshots. The verification field is the decision. A fast trial alone does not authorize a schema change.

```sh
querylens generate shop-example.db --orders 1000 --seed 42
querylens run shop-example.db reports/example --suite --strategy exhaustive --budget 20000 --max-write 100 --repeats 7
querylens run shop-example.db reports/ranked --strategy ml_assisted --model-registry results/ml --repeats 7
```

The default is `--strategy greedy`. Other choices are `heuristic`, `highest_frequency`, `exhaustive` and `ml_assisted`. Historic report keys remain compatible. The separate `--exhaustive` switch adds the exhaustive comparison while keeping the selected strategy. With `--model-registry`, the shortlist also gets its own paired test. Tail estimates depend on sample size. P99 is null below 100 samples.

See the [current validation record](docs/FINAL_AUDIT.md#local-build-recheck) and [phase evidence](docs/PROGRESS.md#phase-map). The public Pages site displays recorded studies. Live jobs require the local service. The checkout includes an MIT license and uses CPU-only defaults.
