# QueryLens

QueryLens benchmarks SQLite queries and recommends indexes under storage and write-cost limits. It tests each configuration on a private copy of a synthetic e-commerce database. It never installs indexes on the source.

**[Explore the live demo](https://sushantkumar31.github.io/QueryLens/)** · [Download the latest release](https://github.com/sushantkumar31/QueryLens/releases/latest) · [Read the experiments](docs/study.md) · [See how it works](docs/engineering.md)

## One workload, two different decisions

In [verified study B](results/verified-repeat/results.json), an index on `orders(customer_id)` reduced estimated mixed-workload time from **20.69 ms to 10.24 ms per cycle**. It used 104 KiB and increased weighted write time by 26.77%. The index passed all four follow-up comparisons for the mixed workload. The write-heavy workload kept the baseline.

These figures come from one 10,000-order dataset. They use warm statement timings, exclude durable commits and vary by machine.

![QueryLens dashboard showing the mixed workload, strategy comparison and verified customer index](docs/dashboard.png)

## Try it

The **[browser demo](https://sushantkumar31.github.io/QueryLens/)** explores five recorded studies. Change the budget in [Index lab](https://sushantkumar31.github.io/QueryLens/#Lab), inspect [query plans](https://sushantkumar31.github.io/QueryLens/#Plans), or compare verified studies A and B in [History](https://sushantkumar31.github.io/QueryLens/#History). The lab ranks measured configurations. Changing a filter doesn’t run SQL or verify a new recommendation.

For **fresh benchmarks**, use Python 3.11+ with SQLite 3.35+ in a virtual environment. From a cloned checkout, run

```sh
python -m pip install .
querylens serve
```

Open [127.0.0.1:8765](http://127.0.0.1:8765) and choose **New benchmark**. The local app accepts 100–100,000 generated orders and saves all three workload profiles under `reports/dashboard/`. Keep the server on loopback. Press Ctrl+C after the study finishes.

## Run a reproducible comparison

Use fresh database and report paths. The following commands measure all 64 subsets of six index candidates twice and flag query medians that increase by more than 15%.

```sh
querylens generate shop.db --orders 10000 --seed 42
querylens run shop.db reports/first --suite --exhaustive --budget 200000 --repeats 31
querylens run shop.db reports/second --suite --exhaustive --budget 200000 --repeats 31
querylens compare reports/first reports/second --strict --threshold 15
```

- **Budget** is additional storage in bytes. `--max-write` limits the percentage increase in weighted write time. Its default of 100 allows double the baseline cost.
- **Verification** tests the greedy proposal on four fresh baseline and candidate pairs in alternating order. At least three pairs must improve weighted time by more than 1% and meet both limits. An inconclusive result recommends no change.
- **Comparison** exits with 0 for no flags, 1 for a regression and 2 for invalid input or incompatible runs. Strict mode also checks the recorded environment and configuration sets. Investigate timing noise before drawing conclusions.

Open `reports/first/index.html` for the report. Each run saves raw samples, SQL, parameters, execution plans and host details in `results.json`. Restore the HTML and CSV exports with `querylens report reports/first`.

## Scope and development

Use trusted QueryLens datasets and reports only. The engine supports predefined SQL and single-user experiments. Leave room for a snapshot, trial copy, indexes and journals.

| Task | Command |
| --- | --- |
| Install for development | `python -m pip install -e ".[test]"` |
| Run tests | `python -m pytest -q` |
| Reproduce the original three dataset settings | `python scripts/study.py` |
| Build the demo from recorded JSON | `python scripts/site.py` |
| Preview the site on port 8000 | `python -m http.server 8000 --bind 127.0.0.1 --directory dist/site` |

The reproduction script requires a fresh `reports/reproduction/` path. Recorded results stay in [results/](results/). The [28-second walkthrough](docs/QueryLens.mp4) covers the original experiment. [GitHub Actions](https://github.com/sushantkumar31/QueryLens/actions) tests Windows and Ubuntu before deploying the demo.
