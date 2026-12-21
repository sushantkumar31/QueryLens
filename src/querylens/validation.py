"""Untimed equivalence checks on disposable SQLite connections."""

import hashlib
import sqlite3
from functools import lru_cache
from itertools import groupby
from operator import itemgetter
from time import monotonic

import sqlglot
from sqlglot import exp

from .plans import quote


@lru_cache(maxsize=128)
def order_keys(sql, names):
    """Resolve outer ORDER BY terms to unambiguous result positions."""
    tree = sqlglot.parse_one(sql, read="sqlite")
    order = tree.args.get("order")
    if not order:
        return ()
    positions = []
    for term in order.expressions:
        expr = term.this
        if (
            isinstance(expr, exp.Literal)
            and expr.is_int
            and 1 <= int(expr.this) <= len(names)
        ):
            positions.append(int(expr.this) - 1)
        elif isinstance(expr, exp.Column) and names.count(expr.name.lower()) == 1:
            positions.append(names.index(expr.name.lower()))
        else:
            # Hidden keys and expressions cannot be recovered from returned rows.
            return ()
    return tuple(positions)


def canonical(rows, sql, description):
    names = tuple(d[0].lower() for d in description)
    positions = order_keys(sql, names)
    if not positions:
        return sorted(rows, key=repr)
    # SQLite may use an implicit non-binary collation on text keys.
    # Preserve the order of provable numeric groups; compare other results as bags.
    if any(isinstance(row[i], str) for row in rows for i in positions):
        return sorted(rows, key=repr)
    return [
        row
        for _, group in groupby(rows, key=itemgetter(*positions))
        for row in sorted(group, key=repr)
    ]


def effects(db, tables):
    """Stream each potentially modified table only on the first warm-up.

    Include hidden row identity where available. A forced table scan avoids
    candidate-dependent traversal order. WITHOUT ROWID uses primary key order.
    """
    end = monotonic() + 30
    result = {}
    for table in sorted(tables):
        target = quote(table)
        columns = {
            row[1].lower() for row in db.execute(f"PRAGMA table_xinfo({target})")
        }
        identity = next(
            (k for k in ("rowid", "_rowid_", "oid") if k not in columns), None
        )
        projection = "*"
        if identity:
            try:
                db.execute(f"SELECT {identity} FROM {target} LIMIT 0")
            except sqlite3.OperationalError as exc:
                if "no such column" not in str(exc):
                    raise
            else:
                projection = identity + ", *"
        # WITHOUT ROWID tables can still use a covering secondary index.
        ordering = ""
        if projection == "*":
            pk = sorted(
                (row[5], quote(row[1]))
                for row in db.execute(f"PRAGMA table_xinfo({target})")
                if row[5]
            )
            if pk:
                ordering = " ORDER BY " + ",".join(name for _, name in pk)
        digest = hashlib.sha256()
        for i, row in enumerate(
            db.execute(f"SELECT {projection} FROM {target} NOT INDEXED{ordering}")
        ):
            if i % 1024 == 0 and monotonic() > end:
                raise TimeoutError("Write validation exceeded 30 seconds")
            digest.update(repr(row).encode("utf8"))
            digest.update(b"\n")
        result[table] = digest.digest()
    return result
