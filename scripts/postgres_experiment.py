"""Synthetic paired trial in a newly initialized, temporary PostgreSQL cluster."""

import argparse
import json
import os
import platform
import random
import secrets
import socket
import statistics
import subprocess
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil
import psycopg
from psycopg import sql

from querylens.benchmark import bootstrap_ci, summarize

REPEATS, WARMUP = 24, 4
SIZES, SEEDS = (2000, 20000), (13, 42)
BUDGETS = (65536, 1048576)
PROFILES = {"read": (100, 1), "mixed": (1, 1), "write": (1, 100)}
READ = "SELECT count(*), sum(amount) FROM {} WHERE bucket=%s AND amount >= %s"
WRITE = (
    "INSERT INTO {} SELECT %s, n FROM generate_series(1,32) n RETURNING bucket, amount"
)


@contextmanager
def disposable_cluster(bindir: Path):
    suffix = ".exe" if os.name == "nt" else ""
    initdb, ctl = (
        bindir.resolve(strict=True) / (name + suffix) for name in ("initdb", "pg_ctl")
    )
    with TemporaryDirectory(prefix="querylens-test-") as tmp:
        data = Path(tmp) / "data"
        password = secrets.token_hex(24)
        pwfile = Path(tmp) / "password"
        pwfile.write_text(password + "\n", encoding="ascii")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.run(
                [
                    initdb,
                    "-D",
                    data,
                    "-U",
                    "querylens",
                    f"--pwfile={pwfile}",
                    "--auth=scram-sha-256",
                    "--encoding=UTF8",
                    "--locale=C",
                    "--no-sync",
                ],
                check=True,
                timeout=120,
                creationflags=flags,
            )
        finally:
            pwfile.unlink()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        control = [ctl, "-D", data, "-w", "-t", "60"]
        try:
            subprocess.run(
                [
                    *control,
                    "-l",
                    Path(tmp) / "server.log",
                    "-o",
                    f"-h 127.0.0.1 -p {port} -B 2048",
                    "start",
                ],
                check=True,
                timeout=90,
                creationflags=flags,
            )
            with psycopg.connect(
                host="127.0.0.1",
                hostaddr="127.0.0.1",
                port=port,
                dbname="postgres",
                user="querylens",
                password=password,
                connect_timeout=5,
                prepare_threshold=None,
                autocommit=True,
            ) as db:
                yield db
        finally:
            if (data / "postmaster.pid").exists():
                subprocess.run(
                    [*control, "-m", "fast", "stop"],
                    check=True,
                    timeout=90,
                    creationflags=flags,
                )


def comparison(a, b):
    return {
        "improvement_pct": 100 * (1 - statistics.median(b) / statistics.median(a)),
        **bootstrap_ci(a, b, paired=True),
    }


def trial(db, size, seed, skewed):
    rng = random.Random(seed)
    rows = [
        (
            0 if skewed and rng.random() < 0.8 else rng.randrange(100),
            rng.randrange(1000),
        )
        for _ in range(size)
    ]
    with db.transaction(force_rollback=True), db.cursor() as cursor:
        cursor.execute("SET LOCAL statement_timeout='5s'")
        cursor.execute("SET LOCAL work_mem='4MB'")
        cursor.execute(
            "CREATE TEMP TABLE baseline(bucket int, amount int) ON COMMIT DROP"
        )
        with cursor.copy("COPY baseline FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
        cursor.execute("CREATE TEMP TABLE candidate ON COMMIT DROP AS TABLE baseline")
        cursor.execute("CREATE INDEX trial_idx ON candidate(bucket,amount)")
        storage = cursor.execute(
            "SELECT pg_relation_size('pg_temp.trial_idx')"
        ).fetchone()[0]
        variants = ["baseline", "candidate"]
        samples = {key: {"read": [], "write": []} for key in variants}
        plans = {}
        queries = {}
        for key in variants:
            table = sql.Identifier("pg_temp", key)
            cursor.execute(sql.SQL("ANALYZE {}").format(table))
            queries[key] = [sql.SQL(text).format(table) for text in (READ, WRITE)]
            plan = sql.SQL("EXPLAIN (FORMAT JSON) ") + queries[key][0]
            plans[key] = cursor.execute(plan, (1, 500)).fetchone()[0][0]["Plan"]
        parameters = []
        for pair in range(-WARMUP, REPEATS):
            bucket, threshold = rng.choice(rows)
            matching = [
                amount for k, amount in rows if k == bucket and amount >= threshold
            ]
            if pair >= 0:
                parameters.append([bucket, threshold])
            for key in variants if pair % 2 == 0 else reversed(variants):
                read, write = queries[key]
                start = time.perf_counter_ns()
                result = cursor.execute(read, (bucket, threshold)).fetchone()
                elapsed = time.perf_counter_ns() - start
                if result != (len(matching), sum(matching)):
                    raise RuntimeError("Incorrect aggregate")
                cursor.execute("SAVEPOINT batch")
                start = time.perf_counter_ns()
                effects = cursor.execute(write, (bucket,)).fetchall()
                inserted = time.perf_counter_ns() - start
                if sorted(effects) != [(bucket, n) for n in range(1, 33)]:
                    raise RuntimeError("Incorrect insert result")
                cursor.execute("ROLLBACK TO batch")
                cursor.execute("RELEASE batch")
                if pair >= 0:
                    samples[key]["read"].append(elapsed)
                    samples[key]["write"].append(inserted)
        for key in variants:
            count = sql.SQL("SELECT count(*) FROM {}").format(
                sql.Identifier("pg_temp", key)
            )
            if cursor.execute(count).fetchone()[0] != size:
                raise RuntimeError("Savepoint rollback failed")
    profiles = {}
    for profile, (reads, writes) in PROFILES.items():
        weighted = [
            [reads * r + writes * w for r, w in zip(s["read"], s["write"], strict=True)]
            for s in samples.values()
        ]
        profiles[profile] = comparison(*weighted)
    timings = {
        k: {op: summarize(v) for op, v in ops.items()} for k, ops in samples.items()
    }
    return {
        "size": size,
        "seed": seed,
        "skewed": skewed,
        "parameters": parameters,
        "timings_ns": timings,
        "plans": plans,
        "index_bytes": storage,
        "budget_feasible": {str(limit): storage <= limit for limit in BUDGETS},
        "write_overhead_pct": -comparison(*(v["write"] for v in samples.values()))[
            "improvement_pct"
        ],
        "read": comparison(*(v["read"] for v in samples.values())),
        "profiles": profiles,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    record = {
        "started": datetime.now(UTC).isoformat(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "psycopg": psycopg.__version__,
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "memory_bytes": psutil.virtual_memory().total,
        "read_sql": READ,
        "write_sql": WRITE,
        "repeats": REPEATS,
        "warmup": WARMUP,
        "profiles_read_insert_batches": PROFILES,
        "cases": [],
    }
    with disposable_cluster(args.bin) as db:
        record["postgres"] = db.execute("SHOW server_version").fetchone()[0]
        for case in product(SIZES, SEEDS, [False, True]):
            if time.monotonic() - start > 180:
                raise TimeoutError("Experiment exceeded 180 seconds")
            record["cases"].append(trial(db, *case))
    record["elapsed_seconds"] = time.monotonic() - start
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(record, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
