"""Experimental shortlisting for a frozen SQLite workload."""

import heapq
import json
import sqlite3
from contextlib import closing
from itertools import combinations
from pathlib import Path
from time import perf_counter

import sqlglot
from sqlglot import exp

from .benchmark import snapshot
from .database import deadline
from .ml import load, score
from .ml_study import features
from .plans import explain, quote
from .recommender import cost, verify


def statistics(db, ops, counts):
    sizes = {t.lower(): n for t, n in counts.items()}
    stats = {}
    cardinality = {}
    for op in ops:
        ast = sqlglot.parse_one(op.sql, read="sqlite")
        tables = list(ast.find_all(exp.Table))
        n = max((sizes.get(t.name.lower(), 0) for t in tables), default=0)
        where = ast.args.get("where")
        distinct = 0
        if len(tables) == 1 and where and n and n <= 100000:
            equality = where.find(exp.EQ)
            if equality and isinstance(equality.this, exp.Column):
                key = (tables[0].name, equality.this.name)
                if key not in cardinality:
                    cols = {
                        row[1].lower()
                        for row in db.execute(f"PRAGMA table_info({quote(key[0])})")
                    }
                    if key[1].lower() in cols:
                        sql = f"SELECT count(DISTINCT {quote(key[1])}) FROM {quote(key[0])}"
                        cardinality[key] = db.execute(sql).fetchone()[0]
                distinct = cardinality.get(key, 0)
        # Approximate uniform equality, one changed row for writes, otherwise full scan.
        fraction = 1 / max(n, 1) if op.write else 1 / max(distinct, 1)
        stats[op.id] = (
            (n, distinct, {op.id: fraction}),
            len(list(ast.find_all(exp.Join))),
            len(list(ast.find_all(exp.Predicate))),
        )
    return stats


def shortlist(lab, ops, extracted, counts, registry, budget, max_write, rounds):
    started = perf_counter()
    version = json.loads((Path(registry) / "active.json").read_text())["version"]
    model = load(registry, version)
    pool = sorted(extracted[0])
    if lab.path.stat().st_size > 64 * 1024**2:
        raise ValueError("Predictive trials require snapshots up to 64 MiB")
    # Bound planning independently of the number of measured configurations.
    configs = [(), *((i,) for i in pool), *list(combinations(pool, 2))[:16]]
    predictions = {}
    drift = set()
    with closing(sqlite3.connect(":memory:", cached_statements=0)) as db:
        snapshot(lab.path, db)
        db.execute("PRAGMA trusted_schema=OFF")
        deadline(db)
        stats = statistics(db, ops, counts)
        for config in configs:
            db.execute("SAVEPOINT planning")
            try:
                for idx in config:
                    db.execute(idx.ddl())
                    db.execute("ANALYZE " + quote(idx.name))
                total = 0
                for op in ops:
                    sizes, joins, predicates = stats[op.id]
                    vector = features(op, config, sizes, explain(db, op))
                    vector.update(joins=joins, predicates=predicates)
                    estimate = score(model, vector)
                    total += op.frequency * estimate["predicted_ns"]
                    drift.update(estimate["drift"])
                predictions[config] = total
            finally:
                db.execute("ROLLBACK TO planning")
                db.execute("RELEASE planning")
    writes = [op for op in ops if op.write]
    baseline = lab.run(())
    write_cost = cost(baseline, writes)
    rows = []
    for config in [(), *heapq.nsmallest(3, configs[1:], key=predictions.get)]:
        trial = lab.run(config)
        actual = cost(trial, ops)
        overhead = 100 * (cost(trial, writes) / write_cost - 1) if write_cost else 0
        rows.append(
            {
                "indexes": trial["indexes"],
                "predicted_ns": predictions[config],
                "weighted_ns": actual,
                "error_ns": abs(actual - predictions[config]),
                "bytes": trial["bytes"],
                "write_pct": overhead,
                "feasible": trial["bytes"] <= budget and overhead <= max_write,
            }
        )
    chosen = min((r for r in rows if r["feasible"]), key=lambda r: r["weighted_ns"])
    elapsed = perf_counter() - started
    check = verify(
        lab, ops, chosen, budget, max_write, extracted=extracted, rounds=rounds
    )
    return {
        "model": version,
        "drift": sorted(drift),
        "planned": len(configs),
        "trials": rows,
        "search_ms": elapsed * 1000,
        "verification": check,
    }
