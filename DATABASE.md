<!-- Generated from docs/DATABASE.md. Maintain the canonical source in docs/. -->
# Application and source databases

To repeat the service integration check, run `python -m scripts.pg_service_smoke /path/to/postgresql/bin` from the repository root as an unprivileged user. The script creates a disposable cluster, migrates an application database, reads a separate inventory source as a SELECT-only role and runs a demo SQLite job through the authenticated service. The recorded Windows check used PostgreSQL 17.12. The test role owns the application database. The separate Compose test confirmed the runtime role could store results but lacked schema CREATE and jobs DELETE.

Use separate databases and credentials for QueryLens metadata and workload sources.
The metadata database contains private workload text, settings, and results.
Restrict access and backups accordingly. Store only a logical source key in a
connection record. Supply source URLs through administrator configuration.

## Application storage

For PostgreSQL, provision an empty, dedicated database. Set
`QUERYLENS_DATABASE_URL` in the environment to a SQLAlchemy
`postgresql+psycopg://...` URL for the migration role. From the checkout run
`python -m alembic upgrade head` and `python -m alembic check`.
Then run the application with a separate role restricted to schema usage
and the required table operations. Never point migrations at a source.
Reverting revision 0001 drops the application tables and their data.

For a new SQLite file, use either the migration workflow with a
`sqlite:///state.db` URL or the local `Database.create()` helper.
The helper does not record a migration version. Use migrations from the start
for persistent deployments. In-memory SQLite is intended for serial tests only.

```mermaid
erDiagram
  USERS ||--o{ CONNECTIONS : owns
  USERS ||--o{ WORKLOADS : owns
  USERS ||--o{ JOBS : submits
  JOBS ||--o| EXPERIMENTS : produces
  USERS o|--o{ AUDIT_EVENTS : initiates
```

Each session commits on normal exit and rolls back on exceptions. Use one
session per thread. The application engine pools connections and checks
liveness on checkout. SQLite enables foreign keys on each connection and
waits up to five seconds for a write lock. SQLite permits one writer at a time.

## Source inspection

`open_adapter(url)` opens one connection per context. Schema discovery
reports default-schema tables, keys, unique and check constraints, reflected
indexes and view names. SQLite counts rows exactly. PostgreSQL uses
`pg_class.reltuples` estimates, where −1 indicates missing statistics.
Expression indexes and complex SQLite check expressions may be omitted by
reflection. Prefer a dedicated PostgreSQL role with a single application
schema on its search path, no creation or administrative privileges, and
SELECT only on approved relations. Revoke unnecessary function and temporary
object privileges. Do not accept user-supplied connection URLs.

SQLite opens a read-only file up to 512 MiB with query-only mode and a
30-second progress deadline. PostgreSQL uses a read-only repeatable-read
transaction, a two-second lock timeout, a 30-second statement timeout and
a server-side cursor for reads. Source sessions always roll back on close.
Plans use SQLite EXPLAIN QUERY PLAN or PostgreSQL EXPLAIN in JSON format
without ANALYZE. Use positional `?` parameters on either server.
Reads return at most 1,000 rows by default and 10,000 when requested.
The row cap does not bound the size of individual values or server work.
SQL validation rejects writes, locks and unrecognized functions. It cannot
guarantee that views or functions have no side effects. Use only trusted
sources and isolated replicas for experimental workloads.

Run `python -m pytest -q tests/test_data_platform.py` with the platform
dependencies. Set `QUERYLENS_TEST_POSTGRES` to a dedicated test source URL
to include live PostgreSQL checks. The SQLite tests cover concurrent
submissions, transaction rollback, snapshot isolation and migration parity.

## PostgreSQL paired experiment

Install the platform extra in a checkout. As an unprivileged user, pass the
directory containing trusted PostgreSQL `initdb` and `pg_ctl` executables.
Specify a fresh output filename to preserve earlier runs.

```sh
python -m pip install -e ".[platform]"
python scripts/postgres_experiment.py --bin /usr/lib/postgresql/17/bin --output reports/pg-repeat.json
```

The script accepts no source URL. It creates a disposable cluster on an
ephemeral loopback port, uses a one-time password and shuts down the server
before writing the output. Each trial rolls back both temporary tables. A
new table with a B-tree on `(bucket, amount)` is compared against an identical
unindexed table after ANALYZE. The generator selects one of 100 buckets and
one of 1,000 amounts uniformly. Skewed trials send 80% of rows to bucket
zero before sampling the remaining rows uniformly. Query parameters come
from sampled rows. Plans use the fixed example bucket 1 and threshold 500.

After four warmups, 24 paired repetitions alternate which table runs first.
Each measures a count and sum followed by a 32-row INSERT RETURNING batch.
The driver checks aggregates against Python, compares returned rows and
rolls back each insert to a savepoint. Final counts must match. Times
include local driver and fetch overhead. They exclude savepoint management,
index construction and durable commits. Ratios of 100:1, 1:1 and 1:100
weight read and batch times per pair to model three workload mixes.
Estimated improvement compares the medians using 1,000 paired bootstrap
resamples. Intervals describe within-run variation only.

[Recorded PostgreSQL 17.12 trial](results/postgres/paired.json) on Windows
used seeds 13 and 42, with two sizes and both distributions. The eight
cases completed in 14.09 seconds including cluster setup and teardown.

| Rows | Distribution | Median read improvement by seed | Index size at creation |
|---|---|---|---|
| 2,000 | Uniform | 36.7%, 34.2% | 64 KiB |
| 2,000 | Skewed | 1.3%, −0.1% | 56 KiB |
| 20,000 | Uniform | 76.4%, 75.6% | 448 KiB |
| 20,000 | Skewed | 42.7%, 33.9% | 240, 232 KiB |

Both 2,000-row skewed read intervals include zero. For 20,000 uniform
rows with seed 13 the 95% read interval was 74.7–78.0%, while the median
insert batch took 40.8% longer. All eight write-heavy point estimates
were negative. The 64 KiB budget admitted only the four smaller cases.
All indexes fit within 1 MiB. Budget checks use the initial index size.
These synthetic measurements cover one session on temporary tables.
Production durability, contention and cache conditions can change the results.

## Independent inspection snapshots

```python
from querylens.adapters import open_adapter

with open_adapter("shop-example.db") as source:
    print(source.capabilities)
    with source.snapshot() as reader:
        print(reader.explain("SELECT count(*) FROM orders"))
```

SQLite copies the current transaction to a query-only private database using the same 512 MiB and 30 second backup limits as the CLI. PostgreSQL exports a repeatable-read snapshot and imports it into a second read-only connection on the same engine. Keep the context short to release locks and old row versions. The exported snapshot shares MVCC visibility, without copying physical files or granting writes. Use regular persistent tables. Session-local objects do not transfer. The schema response includes actual server version and tested PostgreSQL version separately. PostgreSQL 17.12 supports schema, plans and independent readers. Writable benchmark copies, general index search and durable/concurrent trials are flagged false for PostgreSQL.
