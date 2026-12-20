"""Create a standalone SQLite fixture for the custom workload example."""

import argparse
import random
import sqlite3
from contextlib import closing
from pathlib import Path


def create(path, seed):
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE books(
            isbn INTEGER PRIMARY KEY, genre TEXT NOT NULL,
            price INTEGER NOT NULL, title TEXT NOT NULL)""")
        db.executemany(
            "INSERT INTO books VALUES (?, ?, ?, ?)",
            (
                (
                    i,
                    rng.choice(["SF", "History", "Poetry", "Drama", "Travel"]),
                    rng.randint(5, 100),
                    f"Book {i:05d}",
                )
                for i in range(1, 10001)
            ),
        )
        db.execute("CREATE INDEX by_title ON books(title)")
        db.execute("ANALYZE")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    create(args.database, args.seed)
