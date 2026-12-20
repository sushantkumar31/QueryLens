QueryLens 2.1 adds custom SQLite workloads to the CLI. The local dashboard and [public demo](https://sushantkumar31.github.io/QueryLens/) retain their existing synthetic studies.

- Read schema metadata to skip integer primary keys and existing index prefixes. Order composite candidates by equality, range or join, then sort keys.
- Run parameterized reads and writes on isolated copies with `--workload`. The highest-frequency read drives the single-query comparison.
- Report seeded bootstrap intervals from 1,000 resamples for paired verification and regression comparisons. Older reports remain readable.

Install the attached wheel with Python 3.11+ and SQLite 3.35+. Verify it against SHA256SUMS first.

```sh
python -m pip install querylens-2.1.0-py3-none-any.whl
querylens run library.db reports/library --workload workload.json
```

Use trusted inputs. SQL and parameters are included in local results. See the [runnable example](https://github.com/sushantkumar31/QueryLens/tree/v2.1.0/examples) and [three-seed study](https://github.com/sushantkumar31/QueryLens/blob/v2.1.0/docs/study.md) for sample data and limitations.
