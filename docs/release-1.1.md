QueryLens evaluates SQLite indexes against synthetic read, write and mixed workloads. It runs experiments on isolated copies and leaves the source unchanged.

### Changes in 1.1

- Freeze one snapshot per study and reject comparisons across different snapshot fingerprints.
- Verify the greedy proposal with four alternating baseline and candidate pairs. At least three must pass the performance and resource checks.
- Stage output files before publication and validate reports before comparison.
- Add strict regression checks for environment and trial differences.

### Try it locally

Download the wheel and SHA256SUMS. Verify the wheel checksum, then run these commands with Python 3.11 or newer and SQLite 3.35 or newer.

```shell
python -m pip install querylens-1.1.0-py3-none-any.whl
querylens generate sample.db --orders 10000
querylens run sample.db reports/example --suite --budget 200000
```

Open reports/example/index.html and check the verification line. Use fresh paths for subsequent runs. Measurements use warm statement timings and exclude commit costs. The bundled case study and video describe the earlier 1.0 run. Use only trusted QueryLens datasets and reports.
