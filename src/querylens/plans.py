import re
import sqlite3
from dataclasses import dataclass

import sqlglot
from sqlglot import exp


@dataclass(frozen=True, order=True)
class Index:
    table: str
    columns: tuple

    @property
    def name(self):
        return "ql_" + self.table + "_" + "_".join(self.columns)

    def ddl(self):
        if not self.columns or not all(
            re.fullmatch("[a-z][a-z_]*", x) for x in (self.table, *self.columns)
        ):
            raise ValueError("Invalid identifier")
        return f"CREATE INDEX {self.name} ON {self.table} ({','.join(self.columns)})"


def candidates(ops):
    # Only direct columns in trusted SELECT scopes. INTEGER primary keys already have lookups.
    singles, composites, filters = set(), set(), set()
    for op in ops:
        if op.write:
            continue
        tree = sqlglot.parse_one(op.sql, dialect="sqlite")
        for scope in tree.find_all(exp.Select):
            tables = {
                t.alias_or_name: t.name
                for t in scope.find_all(exp.Table)
                if t.find_ancestor(exp.Select) is scope
            }
            grouped = {}
            for clause in [
                scope.args.get("where"),
                *scope.args.get("joins", []),
                scope.args.get("order"),
            ]:
                if clause is None:
                    continue
                for col in clause.find_all(exp.Column):
                    if col.find_ancestor(exp.Select) is not scope:
                        continue
                    table = (
                        tables.get(col.table)
                        if col.table
                        else (next(iter(tables)) if len(tables) == 1 else None)
                    )
                    if (
                        not table
                        or col.name == table.rstrip("s") + "_id"
                        or (table == "order_items" and col.name == "item_id")
                    ):
                        continue
                    idx = Index(table, (col.name,))
                    singles.add(idx)
                    if isinstance(clause, exp.Where):
                        filters.add(idx)
                    cols = grouped.setdefault(table, [])
                    if col.name not in cols:
                        cols.append(col.name)
            for table, cols in grouped.items():
                if len(cols) > 1:
                    composites.add(Index(table, tuple(cols)))
    return sorted(singles) + sorted(composites), sorted(filters)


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
