import hashlib
import json
import os
import platform
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from .benchmark import Lab, snapshot
from .database import readonly
from .plans import candidates
from .recommender import evaluate, verify
from .reporting import render
from .workload import workload


def study(
    path,
    out,
    profile="mixed",
    budget=1048576,
    max_write=100,
    repeats=21,
    warmup=3,
    exhaustive=False,
    suite=False,
):
    if budget < 0 or not 0 <= max_write <= 1e6:
        raise ValueError("Invalid limits")
    if sqlite3.sqlite_version_info < (3, 35):
        raise ValueError("SQLite 3.35 or newer required")
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        frozen = Path(tmp) / "frozen.db"
        with closing(sqlite3.connect(frozen)) as db:
            snapshot(path, db)
        folder = Path(tmp) / "report"
        folder.mkdir()
        data = _evaluate(
            frozen,
            folder,
            profile,
            budget,
            max_write,
            repeats,
            warmup,
            exhaustive,
            suite,
        )
        render(folder)
        folder.rename(out)
        return data


def _evaluate(
    path, out, profile, budget, max_write, repeats, warmup, exhaustive, suite
):
    with closing(readonly(path)) as db:
        records = db.execute(
            "SELECT seed, distribution, n FROM dataset LIMIT 2"
        ).fetchall()
        if len(records) != 1:
            raise ValueError("Expected one dataset metadata row")
        seed, distribution, n = records[0]
        if (
            distribution not in ("uniform", "skew")
            or type(n) != int
            or not 10 <= n <= 1000000
        ):
            raise ValueError("Invalid dataset metadata")
        if db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type IN ('index','trigger','view') LIMIT 1"
        ).fetchone():
            raise ValueError(
                "Use a fresh QueryLens dataset without extra indexes, views or triggers"
            )
        counts = {
            t: db.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
            for t in ("customers", "orders", "products", "order_items")
        }
        if counts["orders"] != n or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Inconsistent dataset")
    with path.open("rb") as f:
        fingerprint = hashlib.file_digest(f, "sha256").hexdigest()
    meta = {
        "snapshot_sha256": fingerprint,
        "format": 2,
        "time": datetime.now(UTC).isoformat(),
        "seed": seed,
        "distribution": distribution,
        "counts": counts,
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "cpu": platform.processor(),
        "threads": os.cpu_count(),
        "os": platform.platform(),
        "repeats": repeats,
        "warmup": warmup,
        "max_write": max_write,
        "budget": budget,
    }
    meta["storage"] = "memory" if path.stat().st_size <= 64 * 1024**2 else "disk"
    ops = workload(profile)
    lab = Lab(path, ops, repeats, warmup)
    profiles = ["mixed", "read", "write"] if suite else [profile]
    results, workloads = {}, {}
    for p in profiles:
        current = workload(p)
        workloads[p] = [asdict(op) for op in current]
        results[p] = evaluate(lab, current, budget, max_write, exhaustive)
        if suite:
            results[p]["uncapped_storage"] = evaluate(lab, current, 2**60, max_write)[
                "greedy"
            ]
    pool, _ = candidates(ops)
    for idx in pool:
        lab.run((idx,))
    data = {
        "verification": {
            p: verify(lab, workload(p), r["greedy"], budget, max_write)
            for p, r in results.items()
        },
        "meta": meta,
        "workloads": workloads,
        "results": results,
        "trials": list(lab.cache.values()),
        "ddl": [idx.ddl() for idx in pool],
    }
    (out / "results.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    return data
