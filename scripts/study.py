"""Run the release matrix in a fresh directory."""

from pathlib import Path

from querylens.database import generate
from querylens.reporting import render
from querylens.study import study

for n, skew in [(10000, False), (10000, True), (100000, False)]:
    name = str(n) + ("-skew" if skew else "-uniform")
    path = Path("study-" + name + ".db")
    generate(path, n, 42, skew)
    folder = Path("results") / name
    study(
        path,
        folder,
        budget=200000,
        repeats=31,
        exhaustive=n == 10000 and not skew,
        suite=True,
    )
    render(folder)
    print(folder, flush=True)
