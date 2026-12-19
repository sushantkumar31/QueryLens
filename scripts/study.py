"""Reproduce the original matrix without changing the recorded studies."""

from pathlib import Path

from querylens.database import generate
from querylens.study import study

root = Path("reports/reproduction")
root.mkdir(parents=True, exist_ok=False)
for n, skew in [(10000, False), (10000, True), (100000, False)]:
    name = str(n) + ("-skew" if skew else "-uniform")
    path = root / (name + ".db")
    generate(path, n, 42, skew)
    folder = root / name
    study(
        path,
        folder,
        budget=200000,
        repeats=31,
        exhaustive=n == 10000 and not skew,
        suite=True,
    )
    print(folder, flush=True)
