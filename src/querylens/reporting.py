import csv
import json
from html import escape

from .recommender import compare


def load(folder):
    return json.loads((folder / "results.json").read_text(encoding="utf8"))


def regressions(base, current, threshold=10):
    if threshold < 0:
        raise ValueError("Negative threshold")
    for key in ("seed", "distribution", "counts", "warmup", "repeats", "storage"):
        if base["meta"][key] != current["meta"][key]:
            raise ValueError("Different benchmark settings: " + key)
    if base["workloads"] != current["workloads"]:
        raise ValueError("Different workloads")
    old = {tuple(t["indexes"]): t for t in base["trials"]}
    changes = []
    for trial in current["trials"]:
        key = tuple(trial["indexes"])
        if key not in old:
            continue
        for name, q in trial["queries"].items():
            previous = old[key]["queries"][name]
            delta = compare(previous["median"], q["median"])
            changes.append(
                dict(
                    indexes=key,
                    query=name,
                    **delta,
                    flagged=delta["regression_pct"] > threshold,
                    plan_changed=q["plan"] != previous["plan"],
                )
            )
    return changes


def render(folder):
    data = load(folder)
    rows = []
    for profile, methods in data["results"].items():
        for method, record in methods.items():
            rows.append(dict(profile=profile, method=method, **record))
    for name, records in [
        ("strategies", rows),
        (
            "latencies",
            [
                dict(
                    trial=i,
                    indexes=t["indexes"],
                    query=q,
                    **{k: v for k, v in r.items() if k not in ("samples", "plan")},
                )
                for i, t in enumerate(data["trials"])
                for q, r in t["queries"].items()
            ],
        ),
    ]:
        with (folder / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=records[0])
            writer.writeheader()
            writer.writerows(records)
    page = """<!doctype html><meta charset=utf-8><title>QueryLens study</title>
<style>body{font:16px system-ui;color:#163041;background:#f5f8fa;margin:5%}
table{border-collapse:collapse;width:100%;background:white}td,th{padding:10px;text-align:right;
border-bottom:1px solid #dae4eb}th{background:#12334a;color:white}td:first-child{text-align:left}
h2,summary{color:#086858}pre{white-space:pre-wrap}summary{cursor:pointer;padding:10px}
.bad{color:#a32e24}small{display:block}</style>
<h1>QueryLens / SQLite study</h1><p>Warm medians weighted by frequency.
Positive savings are faster. Writes exclude commit and rollback. Limits apply to selection.</p>"""
    for profile in data["results"]:
        page += f"<h2>{escape(profile.title())}</h2><table><tr><th>Strategy / indexes</th><th>ms per cycle</th><th>Saved</th><th>Speedup</th><th>Write overhead</th><th>KiB</th><th>Fits</th></tr>"
        for r in rows:
            if r["profile"] != profile:
                continue
            style = "" if r["feasible"] else "bad"
            page += f"""<tr class="{style}"><td>{escape(r["method"])}<small>{escape(", ".join(r["indexes"]))}</small></td>
<td>{r["weighted_ns"] / 1e6:.3f}</td><td>{r["improvement_pct"]:.2f}%</td>
<td>{r["speedup"]:.2f}×</td><td>{r["write_pct"]:+.1f}%</td>
<td>{r["bytes"] / 1024:.1f}</td><td>{r["feasible"]}</td></tr>"""
        page += "</table>"
    page += (
        "<h2>Run settings</h2><pre>"
        + escape(json.dumps(data["meta"], indent=2))
        + "</pre>"
    )
    page += "<h2>Plans and query medians</h2>"
    for i, t in enumerate(data["trials"]):
        page += f"<details><summary>{i} · {escape(', '.join(t['indexes']) or 'Baseline')}</summary>"
        for q, r in t["queries"].items():
            page += f"<b>{escape(q)} · {r['median'] / 1000:.1f} µs</b><pre>"
            page += escape("\n".join(x["detail"] for x in r["plan"])) + "</pre>"
        page += "</details>"
    (folder / "index.html").write_text(page, encoding="utf8")
