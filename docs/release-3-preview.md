# QueryLens 3.0.0.dev0 · Development preview

This branch adds an optional authenticated engineering console alongside the stable SQLite CLI. Existing 2.2 study files and commands remain usable. No stable release is created.

- Inspect read-only SQLite and PostgreSQL schemas and execution plans. Run controlled SQLite studies, view verification results and export raw measurements.
- Compare measured greedy selection with an optional predictive shortlist. The model ranks candidates. Fresh paired trials decide whether to keep them.
- Compare experiments, inspect feature contributions and review cited evidence. Local model selection is experimental. Leave it disabled by default.
- Run with SQLite metadata for a single operator or migrate a separate PostgreSQL application database. Use one scheduler per database.

## Upgrade

Keep the stable installation and its study directory intact. Install the preview in a separate environment from the [checkout](../README.md). Use a fresh private QL_HOME and a new bootstrap password. Never use a workload source as the migration target. The console stores operations, bindings and results. Do not publish that directory.

## Evaluation

See the [engineering audit](FINAL_AUDIT.md), [reproduction commands](../results/audit/README.md), [architecture](DECISIONS.md) and [operator guide](PLATFORM.md). The default extractor outperformed the tiny model on the limited retrieval fixture when scoring whether the expected source appeared in the returned list. The methods return different numbers of sources. Do not infer general model quality from this comparison.

## Rollback

Stop the preview and return to the original environment and release. Retain the preview metadata separately. Avoid migration downgrade on valuable state because it drops tables. Model rollback is separately documented in [ML.md](ML.md).
