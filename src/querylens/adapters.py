"""Bounded inspection and reads on a single read-only source snapshot."""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import sqlglot
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import Connection
from sqlalchemy.pool import NullPool
from sqlglot import exp
from sqlglot.tokens import TokenType

from .benchmark import copy_snapshot
from .database import deadline, readonly
from .persistence import driver_url


def _validate(sql: str, dialect: str) -> None:
    if len(sql) > 65536:
        raise ValueError("SQL exceeds 65536 characters")
    expressions = sqlglot.parse(sql, read=dialect)
    if len(expressions) != 1 or not isinstance(expressions[0], exp.Query):
        raise ValueError("Expected a single read query")
    tree = expressions[0]
    if tree.find(exp.DML, exp.DDL, exp.Into, exp.Lock, exp.Command):
        raise ValueError("Modifications and locks are forbidden")
    for call in tree.find_all(exp.Anonymous):
        if call.name.lower() not in {"strftime", "julianday", "group_concat"}:
            raise ValueError("Unsupported function in source query")


def _postgres_sql(sql: str, params) -> str:
    # Retain original quoting, comments, and parameter order. Escape % for psycopg.
    if not params:
        return sql
    if isinstance(params, dict):
        raise TypeError("Use positional ? bindings for PostgreSQL")
    parts: list[str] = []
    start = 0
    for token in sqlglot.tokenize(sql, read="postgres"):
        if token.token_type == TokenType.PLACEHOLDER:
            parts.extend((sql[start : token.start].replace("%", "%%"), "%s"))
            start = token.end + 1
    parts.append(sql[start:].replace("%", "%%"))
    return "".join(parts)


class Source(ABC):
    dialect: str

    def __init__(self, connection: Connection):
        self._connection = connection
        self._db = connection.connection.driver_connection

    @property
    def capabilities(self) -> dict:
        sqlite = self.dialect == "sqlite"
        return {
            "schema": True,
            "explain": True,
            "read_snapshot": True,
            "private_benchmark_copy": sqlite,
            "index_search": sqlite,
            "durable_trials": sqlite,
            "concurrent_trials": sqlite,
            "server_version": ".".join(
                map(str, self._connection.dialect.server_version_info or ())
            ),
            "postgres_tested_version": None if sqlite else "17.12",
        }

    @contextmanager
    def snapshot(self) -> Iterator["Source"]:
        """Open an independent reader of this transaction's frozen data."""
        if isinstance(self, SQLiteSource):
            with create_engine("sqlite://", poolclass=NullPool).connect() as copy:
                target = copy.connection.driver_connection
                copy_snapshot(self._db, target)
                target.execute("PRAGMA query_only=ON")
                yield SQLiteSource(copy)
        else:
            from psycopg import sql

            with self._connection.engine.connect() as connection:
                token = self._db.execute("SELECT pg_export_snapshot()").fetchone()[0]
                reader = PostgreSQLSource(connection)
                reader._db.execute(
                    sql.SQL("SET TRANSACTION SNAPSHOT {}").format(sql.Literal(token))
                )
                yield reader

    def schema(self) -> dict:
        inspector = inspect(self._connection)
        tables = []
        for name in sorted(inspector.get_table_names()):
            columns = [
                {"name": c["name"], "type": str(c["type"]), "nullable": c["nullable"]}
                for c in inspector.get_columns(name)
            ]
            indexes = [
                {
                    "name": i["name"],
                    "columns": i["column_names"],
                    "unique": bool(i["unique"]),
                    "predicate": str(
                        i.get("dialect_options", {}).get(
                            f"{self._connection.dialect.name}_where", ""
                        )
                    ),
                }
                for i in inspector.get_indexes(name)
            ]
            constraints = [
                {"kind": "unique", "name": u["name"], "columns": u["column_names"]}
                for u in inspector.get_unique_constraints(name)
            ] + [
                {"kind": "check", "name": c["name"], "sql": c["sqltext"]}
                for c in inspector.get_check_constraints(name)
            ]
            tables.append(
                {
                    "name": name,
                    "columns": columns,
                    "primary_key": inspector.get_pk_constraint(name)[
                        "constrained_columns"
                    ],
                    "foreign_keys": inspector.get_foreign_keys(name),
                    "indexes": indexes,
                    "constraints": constraints,
                    "rows": self._rows(name),
                }
            )
        return {
            "dialect": self.dialect,
            "capabilities": self.capabilities,
            "tables": tables,
            "views": inspector.get_view_names(),
        }

    @abstractmethod
    def _rows(self, name: str) -> int:
        """Return the engine's row count or planner estimate."""

    def execute(self, sql: str, params=(), max_rows: int = 1000) -> list[tuple]:
        if not 1 <= max_rows <= 10000:
            raise ValueError("max_rows must be between 1 and 10000")
        _validate(sql, self.dialect)
        return self._query(sql, params, max_rows, False)

    def explain(self, sql: str, params=()) -> list[dict]:
        _validate(sql, self.dialect)
        return self._query(sql, params, 10000, True)

    @abstractmethod
    def _query(self, sql, params, limit, explain):
        """Execute a validated read or return its execution plan."""


class SQLiteSource(Source):
    dialect = "sqlite"

    def __init__(self, connection: Connection):
        super().__init__(connection)
        self._db.execute("PRAGMA trusted_schema=OFF")
        self._db.execute("BEGIN")

    def _rows(self, name):
        quoted = self._connection.dialect.identifier_preparer.quote_identifier(name)
        return self._db.execute(f"SELECT count(*) FROM {quoted}").fetchone()[0]

    def _query(self, sql, params, limit, explain):
        deadline(self._db)
        prefix = "EXPLAIN QUERY PLAN " if explain else ""
        cursor = self._db.execute(prefix + sql, params)
        try:
            rows = cursor.fetchmany(limit)
            if explain:
                return [
                    dict(zip(("id", "parent", "unused", "detail"), row)) for row in rows
                ]
            return rows
        finally:
            cursor.close()


class PostgreSQLSource(Source):
    dialect = "postgres"

    def __init__(self, connection: Connection):
        super().__init__(connection)
        connection.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        connection.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
        connection.exec_driver_sql("SET LOCAL lock_timeout = '2s'")

    def _rows(self, name):
        with self._db.cursor() as cursor:
            cursor.execute(
                "SELECT c.reltuples::bigint FROM pg_class c "
                "JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname=current_schema() AND c.relname=%s",
                (name,),
            )
            return cursor.fetchone()[0]

    def _query(self, sql, params, limit, explain):
        bound = _postgres_sql(sql, params)
        if explain:
            with self._db.cursor() as cursor:
                cursor.execute("EXPLAIN (FORMAT JSON) " + bound, params or None)
                return cursor.fetchone()[0]
        with self._db.cursor(name="querylens_read") as cursor:
            cursor.execute(bound, params or None)
            return cursor.fetchmany(limit)


@contextmanager
def open_adapter(url: str | Path) -> Iterator[Source]:
    """Use administrator-controlled source URLs only. Always roll back on exit."""
    target = driver_url(str(url)) if "://" in str(url) else None
    adapter: type[Source]
    if target is None or target.drivername == "sqlite":
        path = target.database if target else url
        if not path:
            raise ValueError("A SQLite source file is required")
        engine = create_engine(
            "sqlite://", creator=lambda: readonly(path), poolclass=NullPool
        )
        adapter = SQLiteSource
    else:
        engine = create_engine(
            target,
            poolclass=NullPool,
            connect_args={"connect_timeout": 5},
            hide_parameters=True,
        )
        adapter = PostgreSQLSource
    try:
        with engine.connect() as connection:
            yield adapter(connection)
    finally:
        engine.dispose()
