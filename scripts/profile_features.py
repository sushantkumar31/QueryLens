"""Describe the measured training distribution without using holdouts for selection."""

import json
from pathlib import Path

import pandas as pd

from querylens.ml import report

root = Path("results/ml")
digest = report(root)["dataset"]
rows = json.loads((root / (digest + ".json")).read_bytes())
frame = pd.json_normalize([row for row in rows if row["split"] == "train"])
columns = frame.filter(regex=r"^features\.|^actual_ns$")
summary = columns.describe().T
summary["missing"] = columns.isna().sum()
summary["unique"] = columns.nunique()
summary["spearman_latency"] = columns.corr("spearman")["actual_ns"]
print(summary.to_json(orient="index", indent=2))
