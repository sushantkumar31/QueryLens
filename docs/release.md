# QueryLens 2.2.0

QueryLens now checks the contents of modified tables during warm-up, resolves outer SQL ordering and reports the measured Pareto frontier for latency, storage and write cost.

Use `--verification-rounds 6` for three baseline-first and three candidate-first checks. Raw pair timings, median, p95, standard deviation and paired bootstrap bounds accompany the decision. The new timing protocol requires a fresh regression baseline. Existing reports still open.

- [Installation and live demo](https://github.com/sushantkumar31/QueryLens#try-it)
- [Measured outcomes and limitations](https://github.com/sushantkumar31/QueryLens/blob/v2.2.0/docs/validation.md)

Use trusted SQLite databases and workload files locally. Verify the wheel against SHA256SUMS before installation. MIT licensed.
