import sqlite3
from contextlib import closing

import pytest

from querylens.benchmark import measure
from querylens.workload import Operation
from querylens.validation import canonical, order_keys


@pytest.mark.parametrize(
    "sql",
    [
        "select a,b from t /* ORDER BY b */",
        "select * from (select a,b from t order by b)",
        "select a,b from t -- order by b",
        "select a,b from t where b='ORDER BY'",
        "select a,row_number() over (order by b) from t",
    ],
)
def test_only_outer_order(sql):
    assert order_keys(sql, ("a", "b")) == ()


def test_ties_and_duplicates():
    rows = [(None, "c"), (1, "a"), (1, "b"), (1, "a")]

    def check(values):
        return canonical(
            values, "SELECT a,b FROM t ORDER /* sort */ BY 1", (("a",), ("b",))
        )

    assert check(rows) == check([rows[0], rows[2], rows[1], rows[3]])
    assert check(rows) != check(rows[:-1])
    assert check(rows) != check(rows[::-1])


@pytest.mark.parametrize(
    "first,second",
    [
        ("INSERT INTO t VALUES(3,4)", "INSERT INTO t VALUES(3,5)"),
        ("UPDATE t SET x=3 WHERE id=1", "UPDATE t SET x=4 WHERE id=1"),
        ("DELETE FROM t WHERE id=1", "DELETE FROM t WHERE id=2"),
    ],
)
def test_equal_counts_different_effects(first, second):
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(
            "CREATE TABLE t(id INTEGER PRIMARY KEY,x);INSERT INTO t VALUES(1,1),(2,2)"
        )
        expected = {}
        measure(db, Operation("q", first, (), 1, True), 2, 1, expected, True)
        with pytest.raises(ValueError, match="write effects"):
            measure(db, Operation("q", second, (), 1, True), 2, 1, expected, True)
        assert list(db.execute("SELECT * FROM t")) == [(1, 1), (2, 2)]
        assert not db.in_transaction


def test_trigger_and_cascade():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE parent(id INTEGER PRIMARY KEY);
        CREATE TABLE child(id INTEGER PRIMARY KEY REFERENCES parent ON DELETE CASCADE) WITHOUT ROWID;
        CREATE TABLE audit(value);
        INSERT INTO parent VALUES(1);
        INSERT INTO child VALUES(1);
        CREATE TRIGGER log AFTER DELETE ON child BEGIN INSERT INTO audit VALUES(1); END;
        """)
        op = Operation("q", "DELETE FROM parent RETURNING id", (), 1, True)
        expected = {}
        measure(db, op, 2, 1, expected, True)
        assert set(expected[("effects", "q")]) == {"parent", "child", "audit"}
        db.executescript(
            "DROP TRIGGER log; CREATE TRIGGER log AFTER DELETE ON child BEGIN INSERT INTO audit VALUES(2); END;"
        )
        with pytest.raises(ValueError, match="effects"):
            measure(db, op, 2, 1, expected, True)
        assert list(db.execute("SELECT * FROM child")) == [(1,)]
        assert not list(db.execute("SELECT * FROM audit"))


def test_limits_and_randomness():
    with closing(sqlite3.connect(":memory:")) as db:
        with pytest.raises(ValueError, match="exceeds"):
            measure(
                db,
                Operation("q", "SELECT 1 UNION ALL SELECT 2", (), 1),
                2,
                1,
                {},
                True,
                1,
            )
        with pytest.raises(ValueError, match="authorized"):
            measure(db, Operation("q", "SELECT random()", (), 1), 2, 1, {}, True)
