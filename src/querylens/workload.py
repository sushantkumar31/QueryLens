import json
import math
from dataclasses import dataclass
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


@dataclass(frozen=True)
class Operation:
    id: str
    sql: str
    params: tuple | dict
    frequency: int
    write: bool = False


def workload(profile):
    reads, writes = {"read": (10, 1), "mixed": (1, 20), "write": (1, 10000)}[profile]
    return [
        Operation(
            "customer",
            "SELECT COUNT(*) FROM orders WHERE customer_id=?",
            (1,),
            20 * reads,
        ),
        Operation(
            "recent",
            """SELECT order_id, total_amount FROM orders WHERE customer_id=?
                  AND status=? ORDER BY order_date DESC, order_id DESC LIMIT 20""",
            (1, "paid"),
            40 * reads,
        ),
        Operation(
            "range",
            """SELECT status, SUM(total_amount) FROM orders
                  WHERE order_date>=? GROUP BY status""",
            ("2024-12-01",),
            4 * reads,
        ),
        Operation(
            "join",
            """SELECT SUM(i.quantity) FROM order_items i JOIN orders o
                  ON i.order_id=o.order_id WHERE o.customer_id=?""",
            (1,),
            5 * reads,
        ),
        Operation(
            "nested",
            """SELECT COUNT(*) FROM orders WHERE total_amount >
                  (SELECT AVG(total_amount) FROM orders)""",
            (),
            reads,
        ),
        Operation(
            "insert",
            "INSERT INTO orders VALUES(NULL,?,?,?,?) RETURNING *",
            (1, "2025-01-01", "new", 500),
            writes,
            True,
        ),
        Operation(
            "update",
            """UPDATE orders SET status=CASE WHEN status='new' THEN 'paid'
                  ELSE 'new' END WHERE order_id=? RETURNING *""",
            (1,),
            2 * writes,
            True,
        ),
    ]


def load_workload(path, max_frequency=1000000):
    if Path(path).stat().st_size > 1048576:
        raise ValueError("Workload exceeds 1 MiB")
    rows = json.loads(Path(path).read_text(encoding="utf8"))
    if (
        not isinstance(rows, list)
        or len(rows) > 64
        or not rows
        or not all(isinstance(row, dict) for row in rows)
    ):
        raise ValueError("Workload must be a non-empty list of at most 64 operations")
    ops = []
    seen = set()
    for row in rows:
        name = row.get("id")
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError("Operation IDs must be unique non-empty strings")
        seen.add(name)
        freq = row.get("frequency")
        if type(freq) is not int or not 1 <= freq <= max_frequency:
            raise ValueError(
                f"{name}: frequency must be a positive integer at most {max_frequency}"
            )
        params = row.get("params", [])
        if not isinstance(params, (list, dict)) or any(
            not isinstance(v, (str, int, float, type(None)))
            or (isinstance(v, float) and not math.isfinite(v))
            for v in (params.values() if isinstance(params, dict) else params)
        ):
            raise ValueError(
                f"{name}: expected SQLite parameters as an array or object"
            )
        sql = row.get("sql")
        write = row.get("write", False)
        if not isinstance(sql, str) or not sql.strip() or type(write) is not bool:
            raise ValueError(f"{name}: expected SQL text and a boolean write flag")
        try:
            statements = sqlglot.parse(sql, read="sqlite")
        except (SqlglotError, RecursionError) as exc:
            raise ValueError(f"{name}: invalid SQL") from exc
        allowed = (
            (exp.Insert, exp.Update, exp.Delete)
            if write
            else (exp.Select, exp.SetOperation)
        )
        if len(statements) != 1 or not isinstance(statements[0], allowed):
            raise ValueError(
                f"{name}: expected one SELECT or a write marked INSERT, UPDATE or DELETE"
            )
        ops.append(
            Operation(
                name,
                sql,
                tuple(params) if isinstance(params, list) else params,
                freq,
                write,
            )
        )
    if all(op.write for op in ops):
        raise ValueError("At least one read operation is required")
    return ops
