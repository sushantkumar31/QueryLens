import math
import sqlite3
import statistics as stats
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, perf_counter_ns

from .database import deadline, readonly
from .plans import explain


def summarize(samples):
    mean = stats.mean(samples)
    return {
        "min": min(samples),
        "max": max(samples),
        "mean": mean,
        "median": stats.median(samples),
        "p95": sorted(samples)[math.ceil(len(samples) * 0.95) - 1],
        "stdev": stats.stdev(samples),
        "ops_s": 1e9 / mean,
        "samples": samples,
    }


def measure(db, op, repeats, warmup, expected):
    deadline(db)
    plan = explain(db, op)
    samples = []
    for i in range(warmup + repeats):
        if op.write:
            db.execute("SAVEPOINT trial")
        start = perf_counter_ns()
        cur = db.execute(op.sql, op.params)
        rows = cur.fetchall()
        elapsed = perf_counter_ns() - start
        if elapsed <= 0:
            raise ValueError("Clock resolution insufficient for this query")
        if op.write:
            if cur.rowcount != 1:
                raise ValueError("Expected one changed row")
            db.execute("ROLLBACK TO trial")
            db.execute("RELEASE trial")
        elif "ORDER BY" not in op.sql:
            rows.sort()
        if expected.setdefault(op.id, rows) != rows:
            raise ValueError(f"Changed result for {op.id}")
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
        expires = monotonic() + 30

        def check_backup(status, remaining, total):
            if monotonic() > expires:
                raise TimeoutError("Snapshot exceeded 30 seconds")

        source.backup(db, pages=512, progress=check_backup)


class Lab:
    def __init__(self, path, ops, repeats=21, warmup=3):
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
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA max_page_count=262144")
            deadline(db)
            before = used(db)
            for idx in key:
                db.execute(idx.ddl())
                db.execute("ANALYZE " + idx.name)
            db.commit()
            size = used(db) - before
            db.execute("PRAGMA cache_size=-65536")
            db.execute("BEGIN IMMEDIATE")
            results = {
                op.id: measure(db, op, self.repeats, self.warmup, self.expected)
                for op in self.ops
            }
            db.rollback()
            record = {
                "indexes": [i.name for i in key],
                "bytes": size,
                "queries": results,
            }
            return record
