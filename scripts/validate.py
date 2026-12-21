"""Run the release matrix sequentially into a new directory."""

import argparse
import hashlib
from pathlib import Path

from querylens.database import generate
from querylens.study import study

parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
root = parser.parse_args().output
root.mkdir(parents=True, exist_ok=False)
for n, seed, skew, budget in [
    (10000, 42, False, 200000),
    (10000, 43, True, 200000),
    (10000, 44, False, 600000),
    (100000, 42, False, 200000),
]:
    path = root / f"{n}-{seed}.db"
    generate(path, n, seed, skew)
    before = hashlib.sha256(path.read_bytes()).digest()
    out = root / path.stem
    run = study(
        path,
        out,
        budget=budget,
        repeats=31,
        rounds=6,
        exhaustive=n == 10000,
        suite=True,
    )
    if hashlib.sha256(path.read_bytes()).digest() != before:
        raise RuntimeError("Input changed")
    print(
        out,
        len(run["trials"]),
        {p: v["status"] for p, v in run["verification"].items()},
        flush=True,
    )
