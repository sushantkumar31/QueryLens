"""Assemble only the allowlisted dashboard assets and public studies."""

import json
import shutil
from pathlib import Path

root = Path(__file__).resolve().parents[1]
out = root / "dist" / "site"
out.mkdir(parents=True, exist_ok=True)
for name in ("index.html", "app.js", "style.css"):
    shutil.copyfile(root / "src" / "querylens" / "web" / name, out / name)
runs = {
    "verified-repeat": "10k uniform · Verified study B",
    "verified-base": "10k uniform · Verified study A",
    "10000-uniform": "10k uniform · Original",
    "10000-skew": "10k skewed · Original",
    "100000-uniform": "100k uniform · Original",
}
for run in runs:
    (out / run).mkdir(exist_ok=True)
    for file in ("results.json", "latencies.csv", "strategies.csv", "index.html"):
        shutil.copyfile(root / "results" / run / file, out / run / file)
(out / "catalog.json").write_text(
    json.dumps({"runs": list(runs), "labels": list(runs.values())}), encoding="utf8"
)
