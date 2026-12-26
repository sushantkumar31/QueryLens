import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("alembic")

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from querylens.adapters import _postgres_sql, open_adapter
from querylens.persistence import Base, Database, Job, User


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "books.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE authors (id INTEGER PRIMARY KEY, name TEXT UNIQUE);
            CREATE TABLE books (
                id INTEGER PRIMARY KEY,
                author INTEGER REFERENCES authors(id),
                title TEXT NOT NULL,
                CHECK (length(title) > 0)
            );
            CREATE INDEX by_author ON books(author, title);
            CREATE VIEW titles AS SELECT title FROM books;
            INSERT INTO authors VALUES (1, 'Alice');
            INSERT INTO books VALUES (1, 1, 'A'), (2, 1, 'B');
        """)
    return path


def test_sqlite_snapshot(source):
    with open_adapter(source) as db:
        schema = db.schema()
        json.dumps(schema)
        assert schema["capabilities"]["private_benchmark_copy"]
        with db.snapshot() as copy:
            assert copy._db is not db._db
            assert copy.execute("SELECT count(*) FROM books") == [(2,)]
            assert copy.explain("SELECT * FROM books")
            with pytest.raises(sqlite3.OperationalError):
                copy._db.execute("DELETE FROM books")
        assert schema["views"] == ["titles"]
        authors, books = schema["tables"]
        assert authors["constraints"][0]["kind"] == "unique"
        assert books["primary_key"] == ["id"]
        assert books["foreign_keys"][0]["referred_table"] == "authors"
        assert books["indexes"][0]["columns"] == ["author", "title"]
        assert books["constraints"][0]["kind"] == "check"
        assert books["rows"] == 2
        assert db.execute("SELECT * FROM titles ORDER BY title", max_rows=1) == [("A",)]
        assert (
            "by_author"
            in db.explain("SELECT title FROM books WHERE author=?", (1,))[0]["detail"]
        )
        with closing(sqlite3.connect(source)) as writer, writer:
            writer.execute("INSERT INTO books VALUES (3, 1, 'C')")
        assert db.execute("SELECT count(*) FROM books") == [(2,)]
    with open_adapter(f"sqlite:///{source}") as fresh:
        assert fresh.execute("SELECT count(*) FROM books") == [(3,)]


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM books",
        "SELECT 1; DELETE FROM books",
        "SELECT load_extension('x')",
        "PRAGMA query_only=OFF",
        "SELECT * INTO copy FROM books",
    ],
)
def test_read_only(source, sql):
    with open_adapter(source) as db:
        with pytest.raises(ValueError):
            db.execute(sql)
        with pytest.raises(sqlite3.OperationalError):
            db._db.execute("DELETE FROM books")
        with pytest.raises(ValueError):
            db.execute("SELECT 1", max_rows=10001)


def test_missing_file(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError), open_adapter(path):
        pass
    assert not path.exists()


def test_application_transactions(tmp_path):
    app = Database(f"sqlite:///{tmp_path / 'app.db'}")
    app.create()
    try:
        with app.session() as session:
            user = User(username="owner", password_hash="test", role="admin")
            session.add(user)
        with pytest.raises(IntegrityError), app.session() as session:
            session.add(Job(owner_id="missing", settings={}))
        with pytest.raises(RuntimeError), app.session() as session:
            session.add(Job(owner_id=user.id, settings={}))
            session.flush()
            with app.session() as reader:
                assert reader.scalar(select(Job)) is None
            raise RuntimeError

        def enqueue(number):
            with app.session() as session:
                session.add(Job(owner_id=user.id, settings={"n": number}))

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(enqueue, range(12)))
        with app.session() as session:
            assert sorted(
                j.settings["n"] for j in session.scalars(select(Job))
            ) == list(range(12))
    finally:
        app.close()


def test_migrations(tmp_path):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    config.set_main_option("sqlalchemy.url", url)
    app = Database(url)
    try:
        command.upgrade(config, "head")
        command.check(config)
        assert set(Base.metadata.tables) <= set(inspect(app.engine).get_table_names())
        command.downgrade(config, "base")
        assert not set(Base.metadata.tables).intersection(
            inspect(app.engine).get_table_names()
        )
    finally:
        app.close()


def test_postgres_binding():
    assert (
        _postgres_sql("SELECT '?%', ?::int -- ?", (4,)) == "SELECT '?%%', %s::int -- ?"
    )


@pytest.mark.skipif(
    not os.getenv("QUERYLENS_TEST_POSTGRES"), reason="No PostgreSQL test source"
)
def test_postgres_readonly():
    with open_adapter(os.environ["QUERYLENS_TEST_POSTGRES"]) as db:
        assert db.execute("SELECT ?::int", (2,)) == [(2,)]
        assert db.explain("SELECT 1")[0]["Plan"]["Node Type"] == "Result"
        assert db._db.execute("SHOW transaction_read_only").fetchone() == ("on",)
        json.dumps(db.schema())
        assert not db.capabilities["index_search"]
        with db.snapshot() as copy:
            assert copy._db is not db._db
            assert copy._db.execute("SHOW transaction_read_only").fetchone() == ("on",)
            assert copy.execute("SELECT ?::int", (3,)) == [(3,)]
            assert copy.explain("SELECT 1")
            assert copy.schema() == db.schema()
            assert (
                copy._db.execute("SELECT pg_current_snapshot()").fetchone()
                == db._db.execute("SELECT pg_current_snapshot()").fetchone()
            )
