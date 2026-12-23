"""Assemble only the allowlisted dashboard assets and public studies."""

import json
import shutil
from pathlib import Path

from querylens.reporting import render

root = Path(__file__).resolve().parents[1]
out = root / "dist" / "site"
out.mkdir(parents=True, exist_ok=True)
for name in ("index.html", "app.js", "style.css"):
    shutil.copyfile(root / "src" / "querylens" / "web" / name, out / name)
for screenshot in ("console.png", "console-plan.png", "console-model.png"):
    shutil.copyfile(root / "docs" / screenshot, out / screenshot)
index = out / "index.html"
page = index.read_text(encoding="utf8")
title = "QueryLens · SQLite performance"
for marker in (title, '<div id="content">', "QueryLens 3.0 preview"):
    if page.count(marker) != 1:
        raise ValueError(f"Expected one dashboard marker: {marker}")
page = page.replace(title, "QueryLens 3.0 preview · Recorded SQLite studies")

page = page.replace(
    '<div id="content">',
    """<p class="eyebrow">Console screenshots ·
  <a href="console-plan.png">Query plan</a> ·
  <a href="console.png">Verification</a> ·
  <a href="console-model.png">Model comparison</a>
</p><div id="content">""",
)
index.write_text(page, encoding="utf8")
runs = {
    "preview-3": "3.0 preview · 1k orders · Audit run",
    "verified-repeat": "10k uniform · Verified study B",
    "verified-base": "10k uniform · Verified study A",
    "v22-10000-42": "2.2 · 10k uniform · Seed 42",
    "v22-10000-43": "2.2 · 10k skew · Seed 43",
    "v22-10000-44": "2.2 · 10k uniform · Seed 44",
    "v22-100000-42": "2.2 · 100k uniform · Seed 42",
    "10000-uniform": "10k uniform · Original",
    "10000-skew": "10k skewed · Original",
    "100000-uniform": "100k uniform · Original",
}
for run in runs:
    (out / run).mkdir(exist_ok=True)
    source = "audit/suite" if run == "preview-3" else run
    shutil.copyfile(
        root / "results" / source / "results.json", out / run / "results.json"
    )
    render(out / run)
(out / "catalog.json").write_text(
    json.dumps({"runs": list(runs), "labels": list(runs.values())}), encoding="utf8"
)
