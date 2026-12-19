# QueryLens

**Workload-aware SQL performance regression and index recommendation engine**

[Try the interactive dashboard](https://sushantkumar31.github.io/QueryLens/) · [Download version 2.0](https://github.com/sushantkumar31/QueryLens/releases/tag/v2.0.0)

![QueryLens workload overview](docs/dashboard.png)

## Run the web app

Install Python 3.11+ with SQLite 3.35+ and run these commands from the cloned project directory.

```shell
python -m pip install .
querylens serve
```

Open **http://127.0.0.1:8765** and click **New benchmark**. Choose 100 to 100,000 orders, distribution, seed, storage budget, write limit and repetitions. One local job at a time measures all three workloads. Leave the terminal open and press Ctrl+C after measurements finish to stop it. The server reads only its own generated run folders under `reports/dashboard`. Use `--root` to choose a different directory or `--port` to change the port. Keep it local. There is no remote authentication or multi-user isolation.

The free public demo loads five recorded studies and runs the comparisons in the browser. Try setting the **Index lab** storage budget to zero, then compare **Verified study B** with **Verified study A** in **History**. The lab ranks the measured trials available for that study. Only the original greedy proposal receives paired verification. History compares the selected configuration across matching snapshots, falling back to the baseline if necessary. Exports contain the original measurement data, independent of interactive filters.

To preview the public site from a checkout, run `python scripts/site.py` then `python -m http.server 8000 --bind 127.0.0.1 --directory dist/site`. GitHub Actions builds the site from explicitly listed studies on main after the test matrix passes. Local dashboard history stays on your computer.

QueryLens builds a synthetic SQLite store, measures alternative index configurations on isolated copies, and estimates how much time each would save across a weighted mix of reads and writes. It can recommend leaving the schema alone.

[28-second walkthrough](QueryLens.mp4) · [Eight experiments](docs/study.md) · [Architecture and learning guide](docs/engineering.md)

## Version 1.1 operating limits

For offline investigations of trusted QueryLens datasets only. The published study and video describe the original 1.0 run. Version 1.1 freezes a private database snapshot before analysis and fingerprints its bytes. Use a local NTFS volume on Windows or a filesystem supporting hard links on Linux. Reserve space for the snapshot, a trial database, indexes and journals. Keep the results directory private because reports include SQL, parameters and host details.

The greedy row is a proposal. Use the verification line for the final decision. Each proposed configuration gets four fresh baseline/candidate pairs with alternating execution order. Three pairs must each improve the weighted estimate by more than 1% while meeting both limits. Inconclusive runs return no indexes. This is a repeatability check, not a statistical confidence interval. Repeat with independent seeds and review the write measurements. QueryLens never installs an index on the input.

For regression gates use `querylens compare reports/first reports/second --strict`. Different snapshot fingerprints are rejected even when counts match. Strict mode additionally rejects different recorded environments or trial sets. Use exhaustive mode on both runs for consistent coverage. Legacy results can be compared to other legacy results without fingerprint checks. Exit 0 means no threshold crossing, 1 means regression, and 2 means invalid input or failed comparison. A successful run command can still report no recommendation.

If a study fails, check free disk space, SQLite version and dataset integrity before retrying with a fresh destination. Generation and studies stage their outputs before publication. To recover damaged HTML or CSV, run `querylens report reports/first` against intact results.json. Preserve raw results for rollback. No network service, database credentials or background job is required.

## Local demo

Use Python 3.11+ with SQLite 3.35+ for RETURNING. In PowerShell, start in the repository. Skip the first two lines for the existing configured environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[test]"
.\.venv\Scripts\querylens generate shop.db --orders 10000 --seed 42
.\.venv\Scripts\querylens run shop.db reports/first --budget 200000 --max-write 100 --suite --exhaustive --repeats 31
Start-Process reports/first/index.html
.\.venv\Scripts\python -m pytest -q
```

Use fresh database names and output folders. Generation refuses to overwrite existing files. Only use static, trusted databases produced by this generator and trusted local result folders. No arbitrary SQL input or automatic index deployment.

- Add `--skew` during generation to concentrate about 80% of orders on the first 1% of customers.
- Choose `--profile read`, `mixed` (default) or `write`. The suite scores all three and adds a storage-unlimited comparison. The write limit still applies.
- Budget is incremental bytes. The write limit is the maximum percent increase in weighted write time. A limit of 100 allows twice the baseline write time.
- Each run saves raw nanosecond samples, SQL, parameters, plans, environment and index DDL in results.json. Open index.html locally or inspect latencies.csv and strategies.csv. The report command rebuilds these derived files.
- Compare two runs with the same data, profiles and measurement settings. The command emits JSON for shared configurations and exits 1 if a query median rises above the threshold. Exit 2 indicates an input error. Review plan changes and machine differences before interpreting flags.

```powershell
.\.venv\Scripts\querylens run shop.db reports/second --budget 200000 --suite --exhaustive --repeats 31
.\.venv\Scripts\querylens compare reports/first reports/second --threshold 15
```

## Reproduce the study

Run the installed package from an empty working directory with the absolute path to [scripts/study.py](scripts/study.py). It creates three local databases and a results directory. Timings vary. The checked-in [uniform](results/10000-uniform/index.html), [skewed](results/10000-skew/index.html) and [larger](results/100000-uniform/index.html) reports open in a local browser. The ignored reports directory holds scratch runs.

The optional video script uses Windows Segoe UI fonts, Pillow and imageio-ffmpeg. Its captions describe this particular recorded study. Neither video tooling nor an external database service is needed to run QueryLens.
