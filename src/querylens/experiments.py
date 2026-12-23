"""Bounded contention experiment on copies of generated SQLite orders."""

import math
import platform
import random
import sqlite3
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from .benchmark import snapshot
from .database import deadline


def summary(values):
    n = len(values)
    if not n:
        return {"n": 0}
    ordered = sorted(values)
    return {
        "n": n,
        "min": min(values),
        "max": max(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "stdev": statistics.stdev(values) if n > 1 else None,
        "p95": ordered[math.ceil(0.95 * n) - 1] if n >= 20 else None,
        "p99": ordered[math.ceil(0.99 * n) - 1] if n >= 100 else None,
    }


def run_experiment(
    path, workers=2, repeats=10, durable=False, *, warmup=3, seed=42, write_pct=50
):
    import psutil

    if not (
        1 <= workers <= 8
        and 1 <= repeats <= 1000
        and 0 <= warmup <= 100
        and 0 <= write_pct <= 100
    ):
        raise ValueError("Invalid worker, repeat, warmup or write setting")
    started = time.perf_counter()
    process = psutil.Process()
    peak = process.memory_info().rss
    with (
        TemporaryDirectory() as directory,
        closing(sqlite3.connect(Path(directory) / "copy.db")) as master,
    ):
        target = Path(directory) / "copy.db"
        snapshot(path, master)
        deadline(master)
        master.execute("PRAGMA trusted_schema=OFF")
        if master.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
            raise ValueError("WAL unavailable")
        if master.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='trigger'"
        ).fetchone():
            raise ValueError("Generated database without triggers required")
        before = dict(
            master.execute(
                "SELECT order_id,total_amount FROM orders ORDER BY order_id LIMIT 10000"
            )
        )
        if len(before) < workers:
            raise ValueError("Too few orders")
        keys = list(before)

        def begin():
            nonlocal measured, cpu
            measured = time.perf_counter()
            cpu = time.process_time()

        measured = cpu = 0
        barrier = Barrier(workers, action=begin, timeout=10)

        def worker(i):
            try:
                with closing(
                    sqlite3.connect(target, timeout=5, isolation_level=None)
                ) as db:
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("PRAGMA synchronous=FULL")
                    deadline(db)
                    rng = random.Random(seed + i)
                    own = keys[i::workers]
                    expected = {}
                    samples = []
                    for j in range(-warmup, repeats):
                        if j == 0:
                            barrier.wait()
                        if time.perf_counter() - started > 30:
                            raise TimeoutError(
                                "Concurrency experiment exceeded 30 seconds"
                            )
                        key = rng.choice(own)
                        write = rng.randrange(100) < write_pct
                        value = expected.get(key, before[key])
                        if write:
                            if durable and j >= 0:
                                start = time.perf_counter_ns()
                                db.execute("BEGIN IMMEDIATE")
                            else:
                                db.execute("SAVEPOINT probe")
                                start = time.perf_counter_ns()
                            cursor = db.execute(
                                "UPDATE orders SET total_amount=total_amount+1 WHERE order_id=?",
                                (key,),
                            )
                            if durable and j >= 0:
                                db.commit()
                                expected[key] = value + 1
                            elapsed = time.perf_counter_ns() - start
                            if cursor.rowcount != 1 or db.execute(
                                "SELECT total_amount FROM orders WHERE order_id=?",
                                (key,),
                            ).fetchone() != (value + 1,):
                                raise ValueError("Write validation failed")
                            if not durable or j < 0:
                                db.rollback()
                        else:
                            start = time.perf_counter_ns()
                            row = db.execute(
                                "SELECT total_amount FROM orders WHERE order_id=?",
                                (key,),
                            ).fetchone()
                            elapsed = time.perf_counter_ns() - start
                            if row != (value,):
                                raise ValueError("Read validation failed")
                        if j >= 0:
                            samples.append(
                                {
                                    "worker": i,
                                    "iteration": j,
                                    "order_id": key,
                                    "write": write,
                                    "ms": elapsed / 1e6,
                                }
                            )
                    return samples, expected, time.perf_counter(), time.process_time()
            except Exception:
                barrier.abort()
                raise

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(worker, i) for i in range(workers)]
            pending = futures
            while pending:
                _, pending = wait(pending, timeout=0.01)
                peak = max(peak, process.memory_info().rss)
            results = [f.result() for f in futures]
        elapsed = max(r[2] for r in results) - measured
        cpu_seconds = max(r[3] for r in results) - cpu
        raw = []
        for samples, changes, _, _ in results:
            before.update(changes)
            raw.extend(samples)
        if (
            dict(
                master.execute(
                    "SELECT order_id,total_amount FROM orders ORDER BY order_id LIMIT 10000"
                )
            )
            != before
        ):
            raise ValueError("Final state mismatch")
        dataset = master.execute("SELECT seed,distribution,n FROM dataset").fetchone()
        return {
            "workers": workers,
            "repeats": repeats,
            "warmup": warmup,
            "seed": seed,
            "write_pct": write_pct,
            "durable": durable,
            "journal": "WAL",
            "synchronous": "FULL",
            "sqlite": sqlite3.sqlite_version,
            "python": platform.python_version(),
            "system": platform.system(),
            "dataset": dataset,
            "read_ms": summary([s["ms"] for s in raw if not s["write"]]),
            "write_ms": summary([s["ms"] for s in raw if s["write"]]),
            "throughput_ops_sec": len(raw) / elapsed,
            "measured_seconds": elapsed,
            "experiment_seconds": time.perf_counter() - started,
            "cpu_pct": 100 * cpu_seconds / elapsed,
            "sampled_peak_rss_bytes": peak,
            "raw": raw,
        }
