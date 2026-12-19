import os
import random
import sqlite3
import time
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

SCHEMA = """
CREATE TABLE customers(customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL,
 city TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE products(product_id INTEGER PRIMARY KEY, name TEXT NOT NULL,
 category TEXT NOT NULL, price INTEGER NOT NULL CHECK(price>0),
 stock INTEGER NOT NULL CHECK(stock>=0));
CREATE TABLE orders(order_id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers,
 order_date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('paid','sent','new')),
 total_amount INTEGER NOT NULL CHECK(total_amount>0));
CREATE TABLE order_items(item_id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders,
 product_id INTEGER NOT NULL REFERENCES products, quantity INTEGER NOT NULL CHECK(quantity>0),
 unit_price INTEGER NOT NULL CHECK(unit_price>0));
CREATE TABLE dataset(seed INTEGER, distribution TEXT, n INTEGER);
"""


def generate(path, n=10000, seed=42, skew=False):
    if not 10 <= n <= 1000000:
        raise ValueError("Use 10 to 1000000 orders")
    path = Path(path)
    if not -(2**63) <= seed < 2**63:
        raise ValueError("Seed must fit a signed 64-bit integer")
    if path.exists():
        raise FileExistsError(path)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "dataset.db"
        _populate(staged, n, seed, skew)
        if os.name == "nt":
            staged.rename(path)  # Windows rename refuses an existing destination.
        else:
            path.hardlink_to(staged)


def _populate(path, n, seed, skew):
    rng = random.Random(seed)
    customers = n // 10
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        db.execute(
            "INSERT INTO dataset VALUES(?,?,?)",
            (seed, "skew" if skew else "uniform", n),
        )
        db.executemany(
            "INSERT INTO customers VALUES(?,?,?,?)",
            (
                (
                    i,
                    f"Customer {i}",
                    rng.choice(["Delhi", "Pune", "Hyderabad"]),
                    "2023-01-01",
                )
                for i in range(1, customers + 1)
            ),
        )
        prices = {i: rng.randint(100, 50000) for i in range(1, 501)}
        db.executemany(
            "INSERT INTO products VALUES(?,?,?,?,?)",
            ((i, f"Product {i}", f"Group {i % 8}", p, 100) for i, p in prices.items()),
        )
        for start in range(1, n + 1, 1000):
            orders, items = [], []
            for i in range(start, min(start + 1000, n + 1)):
                customer = rng.randint(1, customers)
                if skew and rng.random() < 0.8:
                    customer = rng.randint(1, max(1, customers // 100))
                day = date(2024, 1, 1) + timedelta(days=rng.randrange(365))
                total = 0
                for _ in range(rng.randint(1, 3)):
                    product, qty = rng.randint(1, 500), rng.randint(1, 5)
                    total += prices[product] * qty
                    items.append((i, product, qty, prices[product]))
                orders.append(
                    (
                        i,
                        customer,
                        day.isoformat(),
                        rng.choice(["paid", "sent", "new"]),
                        total,
                    )
                )
            db.executemany("INSERT INTO orders VALUES(?,?,?,?,?)", orders)
            db.executemany("INSERT INTO order_items VALUES(NULL,?,?,?,?)", items)
        db.execute("ANALYZE")


def readonly(path):
    path = Path(path).resolve(strict=True)
    if path.stat().st_size > 512 * 1024**2:
        raise ValueError("Database exceeds 512 MiB")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
    db.execute("PRAGMA query_only=ON")
    deadline(db)
    return db


def deadline(db):
    end = time.monotonic() + 30
    db.set_progress_handler(lambda: int(time.monotonic() > end), 10000)
