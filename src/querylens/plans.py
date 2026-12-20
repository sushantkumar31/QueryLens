import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace

import sqlglot
from sqlglot import exp

from .database import SCHEMA


def quote(name):
    if not name or "\x00" in name:
        raise ValueError("Invalid identifier")
    return '"' + name.replace('"', '""') + '"'


@dataclass(frozen=True, order=True)
class Index:
    table: str
    columns: tuple
    suffix: str = ""

    @property
    def name(self):
        return "ql_" + self.table + "_" + "_".join(self.columns) + self.suffix

    def ddl(self):
        if not self.columns or any(";" in part for part in (self.table, *self.columns)):
            raise ValueError("Invalid identifier")
        name = (
            self.name if re.fullmatch(r"\w+", self.name, re.ASCII) else quote(self.name)
        )
        return f"CREATE INDEX {name} ON {quote(self.table)} ({','.join(map(quote, self.columns))})"


def _schema(db, table):
    info = db.execute(f"PRAGMA table_info({quote(table)})").fetchall()
    columns = {r[1].lower(): r[1] for r in info}
    keys = [r for r in info if r[5]]
    pk = keys[0][1] if len(keys) == 1 and keys[0][2].upper() == "INTEGER" else None
    prefixes = set()
    for _, name, _, _, partial in db.execute(f"PRAGMA index_list({quote(table)})"):
        if partial:
            continue
        cols = []
        for _, _, col in db.execute(f"PRAGMA index_info({quote(name)})"):
            if col is None:
                break
            cols.append(col)
            prefixes.add(tuple(cols))
    return columns, pk, prefixes


def _ordered_columns(scope):
    where = scope.args.get("where")
    if where:
        for predicates in (
            (exp.EQ, exp.In),
            (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Between),
        ):
            for predicate in where.find_all(*predicates, bfs=False):
                if predicate.find_ancestor(exp.Select) is scope:
                    for operand in (predicate.this, predicate.expression):
                        if isinstance(operand, exp.Column):
                            yield operand, True
    for clause in [*scope.args.get("joins", []), scope.args.get("order")]:
        if clause is not None:
            for col in clause.find_all(exp.Column, bfs=False):
                if col.find_ancestor(exp.Select) is scope:
                    yield col, False


def candidates(ops, db=None):
    if db is None:
        with closing(sqlite3.connect(":memory:")) as fallback:
            fallback.executescript(SCHEMA)
            return _extract(ops, fallback, allow_unknown=True)
    return _extract(ops, db, allow_unknown=False)


def _extract(ops, db, allow_unknown):
    singles, composites, filters = set(), set(), set()
    known = {
        name.lower(): name
        for (name,) in db.execute(
            "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT GLOB 'sqlite_*' AND sql NOT LIKE 'CREATE VIRTUAL TABLE%'"
        )
    }
    schemas = {}
    for op in ops:
        if op.write:
            continue
        tree = sqlglot.parse_one(op.sql, dialect="sqlite")
        for scope in tree.find_all(exp.Select):
            tables = {}
            for t in scope.find_all(exp.Table):
                if t.find_ancestor(exp.Select) is not scope or not t.name:
                    continue
                table = known.get(t.name.lower(), t.name if allow_unknown else None)
                if table:
                    tables[t.alias_or_name.lower()] = table
                    if table not in schemas:
                        schemas[table] = _schema(db, table)
            grouped = {}
            for col, is_filter in _ordered_columns(scope):
                matches = [
                    t
                    for alias, t in tables.items()
                    if (not col.table or col.table.lower() == alias)
                    and (not schemas[t][0] or col.name.lower() in schemas[t][0])
                ]
                if len(matches) != 1:
                    continue
                table = matches[0]
                columns, pk, covered = schemas[table]
                name = columns.get(col.name.lower(), col.name)
                if name == pk:
                    continue
                idx = Index(table, (name,))
                if idx.columns not in covered:
                    singles.add(idx)
                    if is_filter:
                        filters.add(idx)
                grouped.setdefault(table, {})[name] = None
            for table, cols in grouped.items():
                if len(cols) > 1 and tuple(cols) not in schemas[table][2]:
                    composites.add(Index(table, tuple(cols)))
    used = {r[0].lower() for r in db.execute("SELECT name FROM sqlite_schema")}
    pool, naive = [], []
    for idx in sorted(singles) + sorted(composites):
        chosen = idx
        counter = 1
        while chosen.name.lower() in used:
            chosen = replace(idx, suffix=f"_{counter}")
            counter += 1
        used.add(chosen.name.lower())
        pool.append(chosen)
        if idx in filters:
            naive.append(chosen)
    return pool, naive


def classify(detail, version=sqlite3.sqlite_version_info):
    if version[:2] < (3, 24):
        detail = detail.replace("SCAN TABLE ", "SCAN ").replace(
            "SEARCH TABLE ", "SEARCH "
        )
    labels = [
        x for x in ("SCAN", "SEARCH", "USE TEMP B-TREE") if detail.startswith(x + " ")
    ]
    labels.extend(x for x in ("USING INDEX", "USING COVERING INDEX") if x in detail)
    return labels or ["UNKNOWN"]


def explain(db, op):
    return [
        {"id": i, "parent": p, "detail": d, "labels": classify(d)}
        for i, p, _, d in db.execute("EXPLAIN QUERY PLAN " + op.sql, op.params)
    ]
