from dataclasses import dataclass


@dataclass(frozen=True)
class Operation:
    id: str
    sql: str
    params: tuple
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
