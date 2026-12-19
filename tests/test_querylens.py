import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from querylens.benchmark import measure, summarize
from querylens.database import generate, readonly
from querylens.plans import Index, candidates, classify
from querylens.recommender import compare, cost, verify
from querylens.reporting import load, regressions, render
from querylens.study import study
from querylens.workload import workload


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "test sample.db"
    generate(path, 200)
    return path


@pytest.mark.parametrize("wins,accepted", [(2, False), (3, True)])
def test_alternating_verification(wins, accepted):
    ops = workload("mixed")
    calls = []

    class FakeLab:
        def fresh(self, key):
            calls.append(bool(key))
            value = 50 if key and len(calls) <= 2 * wins else 100
            return {"queries": {op.id: {"median": value} for op in ops}, "bytes": 100}

    selected = {"indexes": ["ql_orders_customer_id"]}
    check = verify(FakeLab(), ops, selected, 100, 10)
    assert bool(check["indexes"]) == accepted
    assert calls == [False, True, True, False] * 2


def test_bad_inputs_leave_no_partial_output(source, tmp_path):
    out = tmp_path / "study"
    with pytest.raises(ValueError):
        study(source, out, repeats=1)
    assert not out.exists()
    with closing(sqlite3.connect(source)) as db:
        db.execute("CREATE INDEX custom ON orders(status)")
    with pytest.raises(ValueError, match="fresh"):
        study(source, out)
    assert not out.exists()
    bad = tmp_path / "bad.db"
    with pytest.raises(ValueError):
        generate(bad, seed=2**64)
    assert not bad.exists()


def test_snapshot_and_report_validation(source, tmp_path):
    folder = tmp_path / "first"
    first = study(source, folder, repeats=2, budget=0)
    assert load(folder)["meta"]["snapshot_sha256"] == first["meta"]["snapshot_sha256"]
    with closing(sqlite3.connect(source)) as db, db:
        db.execute("UPDATE customers SET city='Mumbai' WHERE customer_id=1")
    second = study(source, tmp_path / "second", repeats=2, budget=0)
    with pytest.raises(ValueError, match="snapshots"):
        regressions(first, second)
    with pytest.raises(ValueError, match="finite"):
        regressions(first, first, float("nan"))
    (folder / "results.json").write_text("{}")
    with pytest.raises(ValueError, match="Malformed"):
        load(folder)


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
