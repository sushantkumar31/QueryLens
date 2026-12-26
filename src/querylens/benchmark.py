import math
import random
import sqlite3
import statistics as stats
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns

from .database import deadline, readonly
from .plans import explain, quote
from .validation import canonical, effects


def bootstrap_ci(baseline, current, *, paired=False, seed=42):
    """Percentile interval for the improvement in median latency."""
    if not baseline or not current or (paired and len(baseline) != len(current)):
        raise ValueError("Expected nonempty samples and matching lengths for pairs")
    if any(
        not math.isfinite(v) or v <= 0 for group in (baseline, current) for v in group
    ):
        raise ValueError("Latencies must be finite and positive")
    rng = random.Random(seed)
    gains = []
    for _ in range(1000):
        if paired:
            indexes = rng.choices(range(len(baseline)), k=len(baseline))
            a = stats.median(baseline[i] for i in indexes)
            b = stats.median(current[i] for i in indexes)
        else:
            a = stats.median(rng.choices(baseline, k=len(baseline)))
            b = stats.median(rng.choices(current, k=len(current)))
        gains.append(100 * (a - b) / a)
    gains.sort()
    return {"ci95_low_pct": gains[24], "ci95_high_pct": gains[974]}


def summarize(samples):
    mean = stats.mean(samples)
    return {
        "min": min(samples),
        "max": max(samples),
        "mean": mean,
        "median": stats.median(samples),
        "p95": sorted(samples)[math.ceil(len(samples) * 0.95) - 1],
        "p99": sorted(samples)[math.ceil(len(samples) * 0.99) - 1] if len(samples) >= 100 else None,
        "stdev": stats.stdev(samples),
        "ops_s": 1e9 / mean,
        "samples": samples,
    }


def _authorize(write, tables):
    allowed = {sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE}
    if write:
        allowed.update(
            (
                sqlite3.SQLITE_INSERT,
                sqlite3.SQLITE_UPDATE,
                sqlite3.SQLITE_DELETE,
                sqlite3.SQLITE_SAVEPOINT,
            )
        )

    def check(action, first, second, schema, trigger):
        if action in (
            sqlite3.SQLITE_INSERT,
            sqlite3.SQLITE_UPDATE,
            sqlite3.SQLITE_DELETE,
        ):
            if schema != "main":
                return sqlite3.SQLITE_DENY
            tables.add(first)
        if action == sqlite3.SQLITE_FUNCTION and second.lower() not in {
            "load_extension",
            "random",
            "randomblob",
            "changes",
            "total_changes",
            "last_insert_rowid",
            "current_timestamp",
            "current_date",
            "current_time",
        }:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY

    return check


def measure(db, op, repeats, warmup, expected, custom=False, max_rows=100000):
    tables = set()
    guard = _authorize(op.write, tables)
    if custom or op.write:
        db.set_authorizer(guard)
    try:
        return _measure(
            db, op, repeats, warmup, expected, custom, max_rows, tables, guard
        )
    except sqlite3.Error as exc:
        raise ValueError(f"{op.id}: {exc}") from exc
    finally:
        if custom or op.write:
            db.set_authorizer(None)


def _measure(db, op, repeats, warmup, expected, custom, max_rows, tables, guard):
    deadline(db)
    plan = explain(db, op)
    samples = []
    for i in range(warmup + repeats):
        if op.write:
            db.execute("SAVEPOINT trial")
        try:
            start = perf_counter_ns()
            cur = db.execute(op.sql, op.params)
            rows = []
            payload = 0
            elapsed = 0
            while True:
                limit = min(16, max_rows + 1 - len(rows))
                batch = cur.fetchmany(limit)
                elapsed += perf_counter_ns() - start
                rows.extend(batch)
                if not batch or len(rows) > max_rows:
                    break
                payload += sum(sys.getsizeof(value) for row in batch for value in row)
                if payload > 16 * 1024**2:
                    cur.close()
                    raise ValueError(f"{op.id}: result exceeds 16 MiB")
                if len(batch) < limit:
                    break
                start = perf_counter_ns()
            if len(rows) > max_rows:
                cur.close()
                raise ValueError(f"{op.id}: result exceeds {max_rows} rows")
            if elapsed <= 0:
                raise ValueError("Clock resolution insufficient for this query")
            if op.write:
                if not custom and cur.rowcount != 1:
                    raise ValueError("Expected one changed row")
                rows.sort(key=repr)
                rows.append(cur.rowcount)
                if i == 0:
                    db.set_authorizer(None)
                    try:
                        state = effects(db, tables)
                    finally:
                        db.set_authorizer(guard)
                    if expected.setdefault(("effects", op.id), state) != state:
                        raise ValueError(f"Changed write effects for {op.id}")
        finally:
            if op.write and db.in_transaction:
                db.execute("ROLLBACK TO trial")
                db.execute("RELEASE trial")
        if not op.write:
            rows = canonical(rows, op.sql, cur.description)
        if expected.setdefault(op.id, rows) != rows:
            raise ValueError(
                f"Changed result for {op.id}. Check nondeterminism and LIMIT ties."
            )
        if i >= warmup:
            samples.append(elapsed)
    return dict(plan=plan, **summarize(samples))


def used(db):
    return (
        db.execute("PRAGMA page_count").fetchone()[0]
        - db.execute("PRAGMA freelist_count").fetchone()[0]
    ) * db.execute("PRAGMA page_size").fetchone()[0]


def snapshot(path, db):
    with closing(readonly(path)) as source:
        copy_snapshot(source, db)


def copy_snapshot(source, db):
    """Bound size and elapsed time for both CLI and adapter snapshots."""
    expires = monotonic() + 30

    def check_backup(status, remaining, total):
        if total * page_size > 512 * 1024**2:
            raise ValueError("Snapshot exceeds 512 MiB")
        if monotonic() > expires:
            raise TimeoutError("Snapshot exceeded 30 seconds")

    page_size = source.execute("PRAGMA page_size").fetchone()[0]
    db.execute(f"PRAGMA page_size={page_size}")
    source.backup(db, pages=512, progress=check_backup)


class Lab:
    def __init__(
        self, path, ops, repeats=21, warmup=3, *, custom=False, max_rows=100000
    ):
        self.max_rows = max_rows
        self.custom = custom
        if not 2 <= repeats <= 1000 or not 1 <= warmup <= 100:
            raise ValueError("Invalid measurement count")
        self.path, self.ops = path, ops
        self.repeats, self.warmup = repeats, warmup
        self.cache, self.expected = {}, {}
        self.run(())

    def run(self, indexes):
        key = tuple(sorted(indexes))
        if key in self.cache:
            return self.cache[key]
        self.cache[key] = self.fresh(key)
        return self.cache[key]

    def fresh(self, key):
        small = Path(self.path).stat().st_size <= 64 * 1024**2
        with (
            TemporaryDirectory() as tmp,
            closing(
                sqlite3.connect(":memory:" if small else Path(tmp) / "trial.db")
            ) as db,
        ):
            snapshot(self.path, db)
            db.execute("PRAGMA trusted_schema=OFF")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * 1024**2)
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA max_page_count=262144")
            deadline(db)
            before = used(db)
            for idx in key:
                db.execute(idx.ddl())
                db.execute("ANALYZE " + quote(idx.name))
            db.commit()
            size = used(db) - before
            db.execute("PRAGMA cache_size=-65536")
            db.execute("BEGIN IMMEDIATE")
            results = {
                op.id: measure(
                    db,
                    op,
                    self.repeats,
                    self.warmup,
                    self.expected,
                    self.custom,
                    self.max_rows,
                )
                for op in self.ops
            }
            db.rollback()
            record = {
                "indexes": [i.name for i in key],
                "bytes": size,
                "queries": results,
            }
            return record
