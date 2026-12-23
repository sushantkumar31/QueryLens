import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

from querylens.analysis import (
    analyze,
    duplicate_groups,
    join_order,
    plan_graph,
    rewrite,
)
from querylens.database import generate
from querylens.experiments import run_experiment, summary


def test_quoted_cte_window_and_join():
    info = analyze(
        'WITH recent AS (SELECT id FROM "My Data" WHERE id>5) SELECT r.id, ROW_NUMBER() OVER (ORDER BY r.id) FROM recent r JOIN users u ON u.id=r.id'
    )
    assert info["tables"] == ['"My Data"', "users"]
    assert info["features"]["operators"]["window"] == 1
    assert info["joins"][0]["left"] == ["r"]
    assert info["predicates"][0]["index_eligible"]
    assert analyze("select * from a where lower(name)='foo'")["diagnostics"]
    assert analyze("SELECT * FROM public.x WHERE id=$1", "postgres")["tables"] == [
        "public.x"
    ]


@pytest.mark.parametrize(
    "sql",
    [
        "BEGIN",
        "ROLLBACK",
        "COMMIT",
        "CREATE VIEW foo AS SELECT * FROM x",
        "DELETE FROM a WHERE v IS NULL",
        "INSERT INTO a VALUES (5)",
        "UPDATE a SET v=4",
        "SELECT v,count(*) FROM a GROUP BY v HAVING count(*)>1",
    ],
)
def test_statement_shapes(sql):
    assert analyze(sql)["normalized"]


def test_groups():
    ops = [
        SimpleNamespace(id=i, sql=q)
        for i, q in enumerate(
            [
                "select a from x where b=3",
                "SELECT a FROM x WHERE b = 4",
                "select a from x where b IS NULL",
            ]
        )
    ]
    assert duplicate_groups(ops) == [[0, 1]]
    with pytest.raises(ValueError):
        analyze("SELECT 1; SELECT 2")


def test_plans():
    result = plan_graph(
        [{"id": i, "parent": p} for i, p in [(1, 0), (2, 1), (3, 1), (4, 2)]]
    )
    assert result["bfs"] == [1, 2, 3, 4]
    assert result["dfs"] == [1, 2, 4, 3]
    with pytest.raises(ValueError):
        plan_graph([{"id": 1, "parent": 1}])
    assert join_order({"a": 100, "b": 10, "c": 1}, {("a", "b"): 0.1, ("b", "c"): 0.1})[
        "order"
    ] == ["c", "b", "a"]
    with pytest.raises(ValueError):
        join_order({"a": 1, "b": 1}, {})


def test_rewrite(tmp_path):
    path = tmp_path / "source.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(
            "CREATE TABLE t(a,b); INSERT INTO t VALUES (1,NULL),(1,NULL),(2,5);"
        )
    before = path.read_bytes()
    result = rewrite(path, "SELECT b FROM t WHERE a=? AND 1=1 ORDER BY b", (1,))
    assert result["status"] == "verified"
    assert "AND" not in result["candidate"]
    for sql in [
        "UPDATE t SET a=1",
        "SELECT random() FROM t WHERE a=1 AND 1=1",
        "SELECT a FROM t WHERE a=1 AND 1=1 LIMIT 1",
    ]:
        assert rewrite(path, sql)["candidate"] is None
    assert path.read_bytes() == before


@pytest.mark.parametrize("durable", [True, False])
def test_experiments(tmp_path, durable):
    pytest.importorskip("psutil")
    path = tmp_path / "test.db"
    generate(path, 1000)
    before = path.read_bytes()
    result = run_experiment(path, 2, 20, durable)
    assert len(result["raw"]) == 40
    assert result["read_ms"]["n"] + result["write_ms"]["n"] == 40
    assert result["write_ms"]["p99"] is None
    assert summary(range(100))["p99"] == 98
    assert path.read_bytes() == before
    with pytest.raises(ValueError):
        run_experiment(path, 9)
