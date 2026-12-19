import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from querylens.benchmark import measure, summarize
from querylens.database import generate, readonly
from querylens.plans import Index, candidates, classify
from querylens.recommender import compare, cost
from querylens.reporting import load, regressions, render
from querylens.study import study
from querylens.workload import workload


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "test sample.db"
    generate(path, 200)
    return path


def test_dataset(source, tmp_path):
    second = tmp_path / "second.db"
    generate(second, 200)
    with closing(readonly(source)) as db, closing(readonly(second)) as other:
        assert list(db.iterdump()) == list(other.iterdump())
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone() == (200,)
        assert not db.execute("""SELECT o.order_id FROM orders o LEFT JOIN order_items i
            ON i.order_id=o.order_id GROUP BY o.order_id
            HAVING o.total_amount IS NOT SUM(quantity*unit_price)""").fetchall()
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM orders")
    with pytest.raises(FileExistsError):
        generate(source)


def test_candidates():
    pool, filters = candidates(workload("mixed"))
    assert len(pool) == len(set(pool)) == 6
    assert Index("orders", ("customer_id", "status", "order_date")) in pool
    assert Index("order_items", ("order_id",)) in pool
    assert Index("orders", ("order_id",)) not in pool
    assert len(filters) == 4
    with pytest.raises(ValueError):
        Index("orders", ("x); DROP TABLE orders",)).ddl()


@pytest.mark.parametrize(
    "detail,version,expected",
    [
        ("SCAN TABLE orders", (3, 22), "SCAN"),
        ("SEARCH o USING COVERING INDEX ix (x=?)", (3, 49), "USING COVERING INDEX"),
        ("SEARCH o USING INDEX ix (x=?)", (3, 49), "USING INDEX"),
        ("USE TEMP B-TREE FOR ORDER BY", (3, 49), "USE TEMP B-TREE"),
        ("future syntax", (4, 0), "UNKNOWN"),
    ],
)
def test_plans(detail, version, expected):
    assert expected in classify(detail, version)


def test_stats():
    s = summarize(list(range(1, 21)))
    assert (s["median"], s["p95"], s["mean"]) == (10.5, 19, 10.5)
    assert compare(100, 50) == {
        "improvement_pct": 50,
        "speedup": 2,
        "regression_pct": -50,
    }
    ops = workload("mixed")
    assert cost({"queries": {o.id: {"median": 1} for o in ops}}, ops) == 130


def test_equivalence_guard(source):
    with (
        closing(readonly(source)) as db,
        pytest.raises(ValueError, match="Changed result"),
    ):
        measure(db, workload("read")[0], 2, 1, {"customer": []})


def test_pipeline(source, tmp_path):
    original = source.read_bytes()
    folder = tmp_path / "run"
    study(source, folder, budget=0, repeats=3, warmup=1, exhaustive=True, suite=True)
    assert source.read_bytes() == original
    render(folder)
    assert "Baseline" in (folder / "index.html").read_text(encoding="utf8")
    data = load(folder)
    assert len(data["trials"]) == 64
    for strategies in data["results"].values():
        for key in ("greedy", "exhaustive"):
            assert strategies[key]["indexes"] == []
    current = deepcopy(data)
    current["trials"][0]["queries"]["recent"]["median"] *= 2
    flagged = [r for r in regressions(data, current) if r["flagged"]]
    assert len(flagged) == 1 and flagged[0]["regression_pct"] == 100
    current["meta"]["seed"] += 1
    with pytest.raises(ValueError):
        regressions(data, current)
