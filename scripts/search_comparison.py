"""Measure strategy-level trade-offs without rewriting the recorded training study."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from querylens.ml import load, report
from querylens.ml_study import optimize
from querylens.monitoring import strategy_frontier

root = Path("results/ml")
version = report(root)["version"]
with TemporaryDirectory() as tmp:
    rows = optimize(Path(tmp), load(root, version))
print(
    json.dumps(
        {
            "model": version,
            "seed": 72,
            "rows": rows,
            "frontier": strategy_frontier(rows),
        },
        indent=2,
    )
)
