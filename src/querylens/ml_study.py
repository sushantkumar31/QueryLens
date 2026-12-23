"""Measured, bounded transfer study on independent SQLite fixtures."""

import random
import sqlite3
from contextlib import closing
from itertools import combinations
from time import perf_counter

from .benchmark import Lab, snapshot
from .ml import FEATURES, score
from .plans import Index, explain
from .recommender import cost, verify
from .workload import Operation


def fixture(directory, family, size, seed):
    table, key, value, suffixes = {
        "train": (
            "sales",
            "region",
            "price",
            ("count(*)", "sum(price)", "avg(price)", "max(price)"),
        ),
        "validation": (
            "events",
            "source",
            "duration",
            ("min(duration)", "total(duration)"),
        ),
        "test": ("books", "genre", "pages", ("sum(pages+1)", "count(distinct pages)")),
        "search": (
            "trips",
            "route",
            "distance",
            ("sum(distance*2)", "avg(distance+1)"),
        ),
    }[family]
    path = directory / f"{table}-{seed}.db"
    rng = random.Random(seed)
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            f"CREATE TABLE {table}(id INTEGER PRIMARY KEY,{key} INT,{value} INT, bucket INT)"
        )
        db.execute("CREATE TABLE tags(id INTEGER PRIMARY KEY, flag INT)")
        db.executemany("INSERT INTO tags VALUES(?,?)", [(i, i % 2) for i in range(50)])
        db.executemany(
            f"INSERT INTO {table} VALUES(?,?,?,?)",
            (
                (i, rng.randrange(50), rng.randrange(1000), rng.randrange(200))
                for i in range(size)
            ),
        )
        db.execute("ANALYZE")
        db.commit()
        distinct = db.execute(f"SELECT count(distinct {key}) FROM {table}").fetchone()[
            0
        ]
        ops = []
        fractions = {}
        for i, expr in enumerate(suffixes):
            where = [f"{key}=?", f"{value}<? AND bucket=?"][i % 2]
            params = [(1,), (300, 4)][i % 2]
            sql = f"SELECT {expr} FROM {table} WHERE {where}"
            ops.append(Operation(f"{family}-{i}", sql, params, 40 - i * 8))
            fractions[ops[-1].id] = (
                db.execute(
                    f"SELECT count(*) FROM {table} WHERE {where}", params
                ).fetchone()[0]
                / size
            )
        if family == "train":
            ops.append(
                Operation(
                    "joined",
                    f"SELECT count(*) FROM {table} JOIN tags ON tags.id={key} WHERE bucket=?",
                    (4,),
                    10,
                )
            )
            fractions["joined"] = (
                db.execute(f"SELECT count(*) FROM {table} WHERE bucket=4").fetchone()[0]
                / size
            )
        if family in ("train", "search"):
            assignment = f"{value}={value}+1" if family == "train" else "bucket=2"
            ops.append(
                Operation(
                    "update-" + family,
                    f"UPDATE {table} SET {assignment} WHERE id=?",
                    (1,),
                    5,
                    True,
                )
            )
            fractions[ops[-1].id] = 1 / size
    pool = [
        Index(table, cols)
        for cols in [(key,), (key, value), (value,), ("bucket", value)]
    ]
    configs = [c for n in range(3) for c in combinations(pool, n)]
    return path, ops, configs, (size, distinct, fractions)


def features(op, config, stats, plan):
    rows, distinct, fractions = stats
    detail = " ".join(item["detail"] for item in plan)
    scan = "SCAN " in detail
    fraction = fractions[op.id]
    return dict(
        zip(
            FEATURES,
            (
                rows,
                distinct,
                fraction,
                rows * int(scan),
                rows * fraction * int(not scan),
                int("SEARCH " in detail),
                int("COVERING" in detail),
                int("TEMP B-TREE" in detail),
                op.sql.count("JOIN"),
                1 + op.sql.count(" AND "),
                int(op.write),
                op.frequency,
                len(config),
                sum(len(idx.columns) for idx in config),
            ),
            strict=True,
        )
    )


def collect(directory):
    for family, sizes, seed in [
        ("train", [1200, 4500, 8000], 42),
        ("validation", [3500], 52),
        ("test", [6000], 62),
    ]:
        for i, size in enumerate(sizes):
            path, ops, configs, stats = fixture(directory, family, size, seed + i)
            lab = Lab(path, ops, 5, 1, custom=True)
            for config in configs:
                if not config and family != "train":
                    continue
                record = lab.run(config)
                for op in ops:
                    query = record["queries"][op.id]
                    yield {
                        "split": family,
                        "snapshot": path.stem,
                        "template": op.id,
                        "config": record["indexes"],
                        "features": features(op, config, stats, query["plan"]),
                        "actual_ns": query["median"],
                        "samples": query["samples"],
                    }


def estimate(model, path, ops, config, stats):
    with closing(sqlite3.connect(":memory:")) as db:
        snapshot(path, db)
        for idx in config:
            db.execute(idx.ddl())
            db.execute("ANALYZE " + idx.name)
        return sum(
            op.frequency
            * score(model, features(op, config, stats, explain(db, op)))["predicted_ns"]
            for op in ops
        )


def optimize(directory, model):
    path, ops, configs, stats = fixture(directory, "search", 7000, 72)
    pool = [c[0] for c in configs if len(c) == 1]
    budget = 256 * 1024
    max_write = 100
    results = []
    for name in ("heuristic", "greedy", "exhaustive", "ml"):
        start = perf_counter()
        lab = Lab(path, ops, 5, 1, custom=True)
        writes = [op for op in ops if op.write]
        base = lab.run(())

        def valid_cost(c, lab=lab, writes=writes, base=base):
            r = lab.run(c)
            if r["bytes"] > budget or cost(r, writes) > cost(base, writes) * (
                1 + max_write / 100
            ):
                return float("inf")
            return cost(r, ops)

        predictions = {}
        if name == "ml":
            predictions = {c: estimate(model, path, ops, c, stats) for c in configs}
            choices = [(), *sorted(configs[1:], key=predictions.get)[:3]]
        elif name == "greedy":
            best = min(configs[:5], key=valid_cost)
            choices = [best] + [c for c in configs[5:] if best and best[0] in c]
        elif name == "heuristic":
            choices = [(), (pool[0],)]
        else:
            choices = configs
        winner = min(choices, key=valid_cost)
        elapsed = (perf_counter() - start) * 1000
        check = verify(
            lab, ops, lab.run(winner), budget, max_write, extracted=(pool, {})
        )
        accepted = winner if check["status"] == "accepted" else ()
        final = lab.fresh(tuple(sorted(accepted)))
        control = lab.fresh(())
        results.append(
            {
                "name": name,
                "evaluations": len(lab.cache),
                "elapsed_ms": elapsed,
                "weighted_ns": cost(final, ops),
                "read_ns": cost(final, [op for op in ops if not op.write]),
                "raw": {"final": final["queries"], "control": control["queries"]},
                "bytes": final["bytes"],
                "indexes": final["indexes"],
                "write_pct": 100 * (cost(final, writes) / cost(control, writes) - 1),
                "verification": check,
                "control_ns": cost(control, ops),
                "prediction_error_ns": abs(predictions[accepted] - cost(final, ops))
                if predictions
                else None,
                "plan_estimates": len(predictions),
                "trials": [
                    {
                        "indexes": r["indexes"],
                        "weighted_ns": cost(r, ops),
                        "bytes": r["bytes"],
                    }
                    for r in lab.cache.values()
                ],
            }
        )
    return results
