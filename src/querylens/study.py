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
from .plans import candidates, quote
from .recommender import STRATEGIES, evaluate, frontier, verify
from .reporting import render
from .workload import load_workload, workload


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
    workload_path=None,
    rounds=4,
    max_rows=100000,
    max_frequency=1000000,
    model_registry=None,
    strategy="greedy",
):
    if strategy not in STRATEGIES:
        raise ValueError("Unknown strategy")
    if strategy == "ml_assisted" and not model_registry:
        raise ValueError("ml_assisted requires --model-registry")
    exhaustive = exhaustive or strategy == "exhaustive"
    if (
        rounds not in range(4, 21, 2)
        or not 1 <= max_rows <= 1000000
        or not 1 <= max_frequency <= 1000000000
    ):
        raise ValueError(
            "Use 4–20 even verification rounds, 1–1000000 rows and 1–1000000000 frequency limit"
        )
    custom = (
        load_workload(workload_path, max_frequency)
        if workload_path is not None
        else None
    )
    if custom and (suite or profile != "mixed"):
        raise ValueError(
            "--workload supplies its own frequencies; omit --suite and --profile"
        )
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
            custom,
            rounds,
            max_rows,
            model_registry,
            strategy,
        )
        render(folder)
        folder.rename(out)
        return data


def _generated_metadata(db):
    records = db.execute("SELECT seed, distribution, n FROM dataset LIMIT 2").fetchall()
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
    return seed, distribution, counts


def _evaluate(
    path,
    out,
    profile,
    budget,
    max_write,
    repeats,
    warmup,
    exhaustive,
    suite,
    custom,
    rounds,
    max_rows,
    model_registry=None,
    strategy="greedy",
):
    ops = custom or workload(profile)
    with closing(readonly(path)) as db:
        if custom:
            tables = [
                name
                for (name,) in db.execute(
                    "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*' AND sql NOT LIKE 'CREATE VIRTUAL TABLE%'"
                )
            ]
            counts = {
                name: db.execute("SELECT COUNT(*) FROM " + quote(name)).fetchone()[0]
                for name in tables
            }
            seed, distribution = None, "custom"
        else:
            seed, distribution, counts = _generated_metadata(db)
        extracted = candidates(ops, db)
        if len(extracted[0]) > 16:
            raise ValueError("Use a smaller workload (maximum 16 candidate indexes)")
        if exhaustive and len(extracted[0]) > 8:
            raise ValueError("Exhaustive search limited to eight candidates")
    with path.open("rb") as f:
        fingerprint = hashlib.file_digest(f, "sha256").hexdigest()
    meta = {
        "snapshot_sha256": fingerprint,
        "format": 2,
        "strategy": strategy,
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
        "verification_rounds": rounds,
        "max_rows": max_rows,
    }
    meta["storage"] = "memory" if path.stat().st_size <= 64 * 1024**2 else "disk"
    lab = Lab(path, ops, repeats, warmup, custom=bool(custom), max_rows=max_rows)
    profiles = (
        ["custom"] if custom else (["mixed", "read", "write"] if suite else [profile])
    )
    results, workloads = {}, {}
    predictive = {}
    for p in profiles:
        current = custom or workload(p)
        if model_registry:
            from .predictive import shortlist

            predictive[p] = shortlist(
                lab, current, extracted, counts, model_registry, budget, max_write, rounds
            )
        workloads[p] = [asdict(op) for op in current]
        results[p] = evaluate(
            lab, current, budget, max_write, exhaustive, extracted=extracted
        )
        if suite:
            results[p]["uncapped_storage"] = evaluate(
                lab, current, 2**60, max_write, extracted=extracted
            )["greedy"]
    pool, _ = extracted
    for idx in pool:
        lab.run((idx,))
    data = {
        "frontier": {
            p: frontier(lab.cache.values(), custom or workload(p)) for p in profiles
        },
        "verification": {
            p: predictive[p]["verification"] if strategy == "ml_assisted" else verify(
                lab,
                custom or workload(p),
                r[STRATEGIES[strategy]],
                budget,
                max_write,
                extracted=extracted,
                rounds=rounds,
            )
            for p, r in results.items()
        },
        "meta": meta,
        "workloads": workloads,
        "results": results,
        "trials": list(lab.cache.values()),
        "ddl": [idx.ddl() for idx in pool],
    }
    if predictive:
        data["predictive"] = predictive
    (out / "results.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    return data
