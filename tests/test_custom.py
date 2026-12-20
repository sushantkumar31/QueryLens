import json
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from querylens.benchmark import bootstrap_ci, measure
from querylens.plans import Index, candidates
from querylens.recommender import compare, verify
from querylens.reporting import load, regressions
from querylens.workload import Operation, load_workload


@pytest.fixture
def library(tmp_path):
    path = tmp_path / "library.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        PRAGMA page_size=8192;
        CREATE TABLE books(isbn INTEGER PRIMARY KEY, genre TEXT, price INTEGER, title TEXT);
        CREATE INDEX catalogue ON books(genre, title);
        CREATE INDEX discounted ON books(price) WHERE price<10;
        INSERT INTO books VALUES(1,'SF',5,'Z'),(2,'SF',24,'A'),(3,'History',15,NULL);
        """)
    return path


def test_catalogue_prefix_and_pk(library):
    with closing(sqlite3.connect(library)) as db:
        ops = [
            Operation(
                "lookup",
                "SELECT * FROM books WHERE isbn=? AND genre=? ORDER BY title",
                (1, "SF"),
                1,
            )
        ]
        pool, naive = candidates(ops, db)
        assert pool == [Index("books", ("title",))]
        assert not naive
        # A partial index does not cover all prices. A covered first column
        # is still useful in a longer, uncovered combination.
        ops = [
            Operation(
                "cheap", "SELECT * FROM books WHERE price>=? AND genre=?", (5, "SF"), 1
            )
        ]
        assert candidates(ops, db)[0] == [
            Index("books", ("price",)),
            Index("books", ("genre", "price")),
        ]


@pytest.mark.parametrize(
    "condition",
    ["price > 2", "price >= 2", "price < 2", "price <= 2", "price BETWEEN 1 AND 3"],
)
def test_ordering(condition):
    op = Operation(
        "sort",
        f"SELECT * FROM inventory i WHERE {condition} AND region IN (1,2) AND sku=? ORDER BY region,title",
        ("X",),
        1,
    )
    assert (
        Index("inventory", ("region", "sku", "price", "title")) in candidates([op])[0]
    )


READ = {
    "id": "browse",
    "sql": "SELECT title FROM books WHERE price >= ? order by title",
    "params": [2],
    "frequency": 4,
    "write": False,
}
WRITE = {
    "id": "increment",
    "sql": "UPDATE books SET price=price+1 WHERE genre=:genre",
    "params": {"genre": "SF"},
    "frequency": 2,
    "write": True,
}


@pytest.mark.parametrize(
    "rows",
    [
        [],
        {},
        [READ, READ],
        [WRITE],
        [READ | {"sql": "DELETE FROM books"}],
        [READ | {"frequency": 0}],
        [READ | {"frequency": True}],
        [READ | {"sql": "SELECT 1; SELECT 2"}],
        [READ | {"sql": "ATTACH DATABASE 'other.db' AS other"}],
        [READ | {"sql": "SELECT * FROM"}],
    ],
)
def test_invalid_workloads(tmp_path, rows):
    spec = tmp_path / "ops.json"
    spec.write_text(json.dumps(rows))
    with pytest.raises(ValueError):
        load_workload(spec)


def run_cli(library, tmp_path, rows):
    spec = tmp_path / "workload.json"
    spec.write_text(json.dumps(rows))
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "querylens.cli",
            "run",
            str(library),
            str(tmp_path / "report"),
            "--workload",
            str(spec),
            "--repeats",
            "3",
            "--warmup",
            "1",
            "--exhaustive",
        ],
        check=False,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("rows", [[READ], [WRITE, READ]])
def test_custom_cli(library, tmp_path, rows):
    original = library.read_bytes()
    result = run_cli(library, tmp_path, rows)
    assert result.returncode == 0, result.stderr
    assert library.read_bytes() == original
    assert "95% bootstrap CI" in result.stdout
    data = load(tmp_path / "report")
    assert data["meta"]["counts"] == {"books": 3}
    assert data["workloads"]["custom"] == rows
    assert "ci95_low_pct" in data["verification"]["custom"]
    if len(rows) == 1:
        assert data["results"]["custom"]["greedy"]["write_pct"] == 0
    assert "95% bootstrap CI" in (tmp_path / "report/index.html").read_text(
        encoding="utf8"
    )
    assert all("ci95_high_pct" in c for c in regressions(data, data))


@pytest.mark.parametrize(
    "sql", ["SELECT * FROM absent", "SELECT ? + ?", "SELECT load_extension(?)"]
)
def test_sqlite_validation(library, tmp_path, sql):
    result = run_cli(library, tmp_path, [READ | {"sql": sql}])
    assert result.returncode == 2
    assert not (tmp_path / "report").exists()


def test_lowercase_order_and_rollback(library):
    with closing(sqlite3.connect(library)) as db:
        expected = {}
        op = Operation("titles", "select isbn from books order by isbn desc", (), 1)
        measure(db, op, 2, 1, expected, True)
        assert expected["titles"] == [(3,), (2,), (1,)]
        update = Operation("raise", "UPDATE books SET price=price+10", (), 1, True)
        measure(db, update, 2, 1, expected, True)
        assert db.execute("SELECT sum(price) FROM books").fetchone() == (44,)


def test_bootstrap():
    assert bootstrap_ci([10], [15]) == {"ci95_low_pct": -50, "ci95_high_pct": -50}
    assert bootstrap_ci([10, 20, 30], [5, 10, 15], paired=True) == {
        "ci95_low_pct": 50,
        "ci95_high_pct": 50,
    }
    a, b = [20, 40, 50], [10, 20, 30]
    ci = bootstrap_ci(a, b)
    assert ci == bootstrap_ci(a, b)
    assert ci["ci95_low_pct"] < compare(a, b)["improvement_pct"] < ci["ci95_high_pct"]
    for bad in ([], [0], [-1], [float("inf")]):
        with pytest.raises(ValueError):
            bootstrap_ci(bad, b)
    with pytest.raises(ValueError):
        bootstrap_ci([1], b, paired=True)


def test_paired_verification():
    class Trial:
        def fresh(self, key):
            return {"bytes": 1, "queries": {"q": {"median": 10 if key else 20}}}

    op = Operation("q", "SELECT * FROM inventory WHERE price=?", (5,), 1)
    result = verify(Trial(), [op], {"indexes": ["ql_inventory_price"]}, 100, 0)
    assert result["ci95_low_pct"] == result["ci95_high_pct"] == 50
    assert result["status"] == "accepted"
