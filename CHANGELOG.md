# Changelog

## 2.2.0

- Compare affected table contents on a rolled-back warm-up and canonicalize SQL results by supported outer ordering.
- Inspect key directions and collation metadata with index_xinfo. Separate aliases in self-joins.
- Bound returned rows, statement payloads, workload sizes and frequencies.
- Configure balanced verification rounds, retain paired samples and reject unstable or over-budget proposals.
- Show measured Pareto trade-offs in HTML and the dashboard. Publish [four validation studies](docs/validation.md).
- Require matching timing protocols for regression comparison. Recreate baselines when moving from 2.1.
- Gate releases on cross-platform tests, statement coverage and package checks. Adopt MIT.

## 2.1.0

[Custom workloads, schema introspection and bootstrap intervals](docs/release-2.1.md).

## 2.0.0

[Local dashboard and public interactive study explorer](docs/release-2.0.md).

## 1.1.0

[Frozen database snapshots, paired verification and strict comparison](https://github.com/sushantkumar31/QueryLens/releases/tag/v1.1.0).

## Unreleased 3.0 preview updates

- Added independent snapshot readers and engine capability reporting.
- Added CLI strategy selection, a 100-sample P99 threshold and timed_out job status with legacy retry support.
- Registered data-only Ridge candidates in local MLflow and added optional direct CPU evidence selection.
- Extended CI with mypy, Gitleaks, 90% platform coverage and a Compose smoke job.
