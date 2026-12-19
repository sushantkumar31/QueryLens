import json
import os
import platform
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime

from .benchmark import Lab
from .database import readonly
from .plans import candidates
from .recommender import evaluate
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
    out.mkdir(parents=True, exist_ok=False)
    with closing(readonly(path)) as db:
        seed, distribution, _n = db.execute("SELECT * FROM dataset").fetchone()
        counts = {
            t: db.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
            for t in ("customers", "orders", "products", "order_items")
        }
    meta = {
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
        "meta": meta,
        "workloads": workloads,
        "results": results,
        "trials": list(lab.cache.values()),
        "ddl": [idx.ddl() for idx in pool],
    }
    (out / "results.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    return data
