# QueryLens

QueryLens benchmarks SQLite workloads and recommends indexes under storage and write-cost limits. Supply your own database and parameterized SQL through the CLI, or generate synthetic orders in the local dashboard. Every experiment runs on a private snapshot.

**[Explore the live demo](https://sushantkumar31.github.io/QueryLens/)** · [Download the latest release](https://github.com/sushantkumar31/QueryLens/releases/latest) · [Read the experiments](docs/study.md) · [See how it works](docs/engineering.md)

## One workload, two different decisions

In [verified study B](results/verified-repeat/results.json), QueryLens measured **64 index configurations**. An index on `orders(customer_id)` reduced estimated mixed-workload time by **50.5%**, from 20.69 ms to 10.24 ms per cycle. It used 104 KiB and increased weighted write time by 26.77%. The index passed all four follow-up comparisons for the mixed workload. The write-heavy workload kept the baseline.

These figures come from one 10,000-order dataset. They use warm statement timings, exclude durable commits and vary by machine.

![QueryLens dashboard showing the mixed workload, strategy comparison and verified customer index](docs/dashboard.png)

## Try it

The **[browser demo](https://sushantkumar31.github.io/QueryLens/)** explores five recorded studies. Change the budget in [Index lab](https://sushantkumar31.github.io/QueryLens/#Lab), inspect [query plans](https://sushantkumar31.github.io/QueryLens/#Plans), or compare verified studies A and B in [History](https://sushantkumar31.github.io/QueryLens/#History). The lab ranks measured configurations. Changing a filter doesn’t run SQL or verify a new recommendation.

For **fresh benchmarks**, use Python 3.11+ with SQLite 3.35+ in a virtual environment.

Install directly from GitHub with `python -m pip install git+https://github.com/sushantkumar31/QueryLens.git@v2.1.0`, then run `querylens serve`.

Alternatively, from a cloned checkout, run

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

The file defines one `custom` profile. Omit `--suite` and `--profile`. Use trusted files and deterministic statements with bounded results. SQL and bound values appear in the local reports. Existing indexes stay in the baseline. Custom workloads run through the CLI only.

## Run a reproducible comparison

Use fresh database and report paths. The following commands measure all 64 subsets of six index candidates twice and flag query medians that increase by more than 15%.

```sh
querylens generate shop.db --orders 10000 --seed 42
querylens run shop.db reports/first --suite --exhaustive --budget 200000 --repeats 31
querylens run shop.db reports/second --suite --exhaustive --budget 200000 --repeats 31
querylens compare reports/first reports/second --strict --threshold 15
```

- **Budget** is additional storage in bytes. `--max-write` limits the percentage increase in weighted write time. Its default of 100 allows double the baseline cost.
- **Verification** tests the greedy proposal on four fresh baseline and candidate pairs in alternating order. At least three pairs must improve weighted time by more than 1% and meet both limits. QueryLens reports a 95% bootstrap confidence interval for the improvement alongside this check. An inconclusive result recommends no change.
- **Comparison** exits with 0 for no flags, 1 for a regression and 2 for invalid input or incompatible runs. Strict mode also checks the recorded environment and configuration sets. Investigate timing noise before drawing conclusions.

Open `reports/first/index.html` for the report. Each run saves raw samples, SQL, parameters, execution plans and host details in `results.json`. Restore the HTML and CSV exports with `querylens report reports/first`.

## Scope and development

Use trusted SQLite databases, workloads and reports only. The local web app uses the predefined synthetic workloads. Leave room for a snapshot, trial copy, indexes and journals.

| Task | Command |
| --- | --- |
| Install for development | `python -m pip install -e ".[test]"` |
| Run tests | `python -m pytest -q` |
| Reproduce the original three dataset settings | `python scripts/study.py` |
| Build the demo from recorded JSON | `python scripts/site.py` |
| Preview the site on port 8000 | `python -m http.server 8000 --bind 127.0.0.1 --directory dist/site` |

The reproduction script requires a fresh `reports/reproduction/` path. Recorded results stay in [results/](results/). The [28-second walkthrough](docs/QueryLens.mp4) covers the original experiment. [GitHub Actions](https://github.com/sushantkumar31/QueryLens/actions) tests Windows and Ubuntu before deploying the demo.
