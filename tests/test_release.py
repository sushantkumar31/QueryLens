import json
import sqlite3
import sys
from contextlib import closing

import pytest

from querylens.cli import main
from querylens.database import deadline, readonly
from querylens.plans import Index, candidates
from querylens.recommender import frontier, verify
from querylens.reporting import load
from querylens.workload import Operation, load_workload


def test_commands(tmp_path, monkeypatch, capsys):
    def cli(*args):
        monkeypatch.setattr(sys, "argv", ["querylens", *map(str, args)])
        return main()

    path = tmp_path / "db.sqlite"
    first = tmp_path / "first"
    second = tmp_path / "second"
    cli("generate", path, "--orders", 100, "--skew")
    before = path.read_bytes()
    cli("run", path, first, "--repeats", 3, "--verification-rounds", 6)
    assert path.read_bytes() == before
    assert load(first)["meta"]["verification_rounds"] == 6
    cli("report", first)
    assert "Pareto" in (first / "index.html").read_text(encoding="utf8")
    assert cli("compare", first, first, "--strict") == 0
    second.mkdir()
    record = load(first)
    record["trials"][0]["queries"]["recent"]["median"] *= 2
    record["meta"]["cpu"] = "other"
    record["trials"].pop()
    (second / "results.json").write_text(json.dumps(record))
    assert cli("compare", first, second) == 1
    assert "Differences" in capsys.readouterr().err
    for args in [
        ("compare", first, second, "--strict"),
        ("generate", path),
        ("serve", "--port", -1),
        ("run", path, first),
        ("run", path, tmp_path / "other", "--verification-rounds", 5),
        ("run", path, first, "--repeats", "bad"),
        ("report", tmp_path),
    ]:
        with pytest.raises(SystemExit) as error:
            cli(*args)
        assert error.value.code == 2
    with pytest.raises(SystemExit) as version:
        cli("--version")
    assert version.value.code == 0


def test_schema():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        CREATE TABLE stuff(id TEXT PRIMARY KEY,a TEXT,b INTEGER,c INTEGER,"weird id" TEXT) WITHOUT ROWID;
        CREATE INDEX special ON stuff(a COLLATE NOCASE);
        CREATE INDEX mixed ON stuff(b ASC,c DESC);
        CREATE INDEX expression ON stuff(lower(a));
        """)

        def pool(sql):
            return candidates([Operation("q", sql, (), 1)], db)[0]

        assert pool("SELECT * FROM stuff WHERE id='i'") == []
        assert Index("stuff", ("a",)) in pool("SELECT * FROM stuff WHERE a='X'")
        assert Index("stuff", ("b", "c")) in pool("SELECT * FROM stuff ORDER BY b,c")
        assert len(pool("SELECT * FROM stuff ORDER BY b DESC,c ASC")) == 1
        assert all(
            len(i.columns) == 1
            for i in pool("SELECT * FROM stuff x JOIN stuff y ON x.a=y.c")
        )
        assert not pool("WITH stuff AS (SELECT 1 AS a) SELECT * FROM stuff WHERE a=1")
        idx = pool('SELECT * FROM stuff WHERE "weird id"=1')[0]
        db.execute(idx.ddl())


def test_resource_limits(tmp_path, monkeypatch):
    path = tmp_path / "ops"
    path.write_text('[{"id":"a","sql":"SELECT 1","frequency":101}]')
    with pytest.raises(ValueError, match="100"):
        load_workload(path, 100)
    with path.open("wb") as f:
        f.truncate(1048577)
    with pytest.raises(ValueError, match="MiB"):
        load_workload(path)
    with path.open("wb") as f:
        f.truncate(512 * 1024**2 + 1)
    with pytest.raises(ValueError, match="512"):
        readonly(path)
    with closing(sqlite3.connect(":memory:")) as db:
        monkeypatch.setattr("querylens.database.time.monotonic", iter([0, 31]).__next__)
        deadline(db)
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            db.execute(
                "WITH RECURSIVE t(n) AS (VALUES(0) UNION ALL SELECT n+1 FROM t WHERE n<20000) SELECT sum(n) FROM t"
            )


def test_verification_and_tradeoffs():
    ops = [
        Operation("q", "SELECT * FROM t WHERE x=1", (), 1),
        Operation("w", "UPDATE t SET x=1", (), 1, True),
    ]

    def record(read, write, size):
        return {
            "bytes": size,
            "queries": {"q": {"median": read}, "w": {"median": write}},
        }

    rows = [
        record(100, 10, 0),
        record(50, 12, 20),
        record(60, 14, 21),
        record(45, 17, 30),
    ]
    assert frontier(rows, ops) == [0, 1]

    class Lab:
        def fresh(self, key):
            return rows[1 if key else 0]

    for budget, limit, status in [
        (20, 20, "accepted"),
        (19, 20, "inconclusive"),
        (20, 19, "inconclusive"),
    ]:
        check = verify(Lab(), ops, {"indexes": ["ql_t_x"]}, budget, limit, rounds=6)
        assert check["status"] == status
        assert sum(p["baseline_first"] for p in check["pairs"]) == 3
        assert check["candidate_ns"]["p95"] == 62


def test_dashboard_failure(tmp_path, monkeypatch):
    from querylens.server import Dashboard

    def fail(*args):
        raise RuntimeError("fixture error")

    monkeypatch.setattr("querylens.server.generate", fail)
    with Dashboard(0, tmp_path) as server:
        server.execute({"orders": 100, "seed": 42, "skew": False}, "run")
        assert server.state == {"status": "error", "message": "fixture error"}
        assert server.catalog() == []
