import csv
import json
import math
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .recommender import compare


def load(folder):
    path = folder / "results.json"
    if path.stat().st_size > 128 * 1024**2:
        raise ValueError("Report exceeds 128 MiB")
    data = json.loads(path.read_text(encoding="utf8"))
    try:
        meta = data["meta"]
        required = {"seed", "distribution", "counts", "warmup", "repeats", "storage"}
        if not required.issubset(meta):
            raise ValueError("Incomplete benchmark settings")
        if meta.get("format", 1) not in (1, 2) or (
            meta.get("format") == 2 and not meta.get("snapshot_sha256")
        ):
            raise ValueError("Unsupported or incomplete report metadata")
        if (
            not data["results"]
            or not data["trials"]
            or data["trials"][0]["indexes"] != []
        ):
            raise ValueError("Missing baseline or results")
        names = {op["id"] for op in next(iter(data["workloads"].values()))}
        seen = set()
        for trial in data["trials"]:
            key = tuple(trial["indexes"])
            if key in seen or not names or set(trial["queries"]) != names:
                raise ValueError("Duplicate configuration or incomplete queries")
            seen.add(key)
            for q in trial["queries"].values():
                if (
                    not math.isfinite(q["median"])
                    or q["median"] <= 0
                    or len(q["samples"]) != meta["repeats"]
                ):
                    raise ValueError("Invalid query measurements")
                for node in q["plan"]:
                    if not isinstance(node["detail"], str):
                        raise TypeError("Invalid plan")
    except (KeyError, TypeError, IndexError, AttributeError, StopIteration) as exc:
        raise ValueError(f"Malformed report in {path}") from exc
    return data


def regressions(base, current, threshold=10):
    if not math.isfinite(threshold) or threshold < 0:
        raise ValueError("Threshold must be finite and nonnegative")
    if base["meta"].get("snapshot_sha256") != current["meta"].get("snapshot_sha256"):
        raise ValueError("Different database snapshots or report versions")
    for key in ("seed", "distribution", "counts", "warmup", "repeats", "storage"):
        if base["meta"][key] != current["meta"][key]:
            raise ValueError("Different benchmark settings: " + key)
    if ("verification_rounds" in base["meta"]) != ("verification_rounds" in current["meta"]):
        raise ValueError("Different timing protocols")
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
            delta = compare(
                previous["median"],
                q["median"],
                baseline_samples=previous["samples"],
                current_samples=q["samples"],
            )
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
    with TemporaryDirectory(dir=folder) as tmp:
        try:
            _write(Path(tmp), data)
        except (KeyError, TypeError, IndexError, AttributeError) as exc:
            raise ValueError("Malformed report fields") from exc
        for file in Path(tmp).iterdir():
            file.replace(folder / file.name)


def _write(folder, data):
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
        predicted = data.get("predictive", {}).get(profile)
        if predicted:
            decision = predicted["verification"]
            page += f"<p>Predictive verification <strong>{escape(decision['status'])}</strong> · Recommended indexes {escape(', '.join(decision['indexes']) or 'none')}</p>"
        check = data.get("verification", {}).get(profile)
        if check:
            passes = sum(pair["passed"] for pair in check["pairs"])
            page += f"<p>Greedy verification <strong>{escape(check['status'])}</strong> · {passes}/{len(check['pairs'])} pairs passed · Recommended indexes {escape(', '.join(check['indexes']) or 'none')}</p>"
            if check.get("ci95_low_pct") is not None:
                page += f"<p>95% bootstrap CI for proposed improvement: {check['ci95_low_pct']:.2f}% to {check['ci95_high_pct']:.2f}%</p>"
            elif "ci95_low_pct" in check:
                page += "<p>95% bootstrap CI unavailable (no proposed change).</p>"
            if "candidate_ns" in check:
                stats = check["candidate_ns"]
                page += f"<p>Follow-up candidate cycle in ms · median {stats['median'] / 1e6:.3f} · p95 {stats['p95'] / 1e6:.3f} · sample SD {stats['stdev'] / 1e6:.3f}</p>"
        if profile in data.get("frontier", {}):
            page += "<details><summary>Measured Pareto frontier · trade-offs, not verified recommendations</summary>"
            for i in data["frontier"][profile]:
                t = data["trials"][i]

                def weighted(trial, only_writes=False, profile=profile):
                    return sum(
                        o["frequency"] * trial["queries"][o["id"]]["median"]
                        for o in data["workloads"][profile]
                        if not only_writes or o["write"]
                    )

                base = weighted(data["trials"][0], True)
                delta = 100 * (weighted(t, True) / base - 1) if base else 0
                page += f"<p>Trial {i} · {escape(', '.join(t['indexes']) or 'Baseline')} · {weighted(t) / 1e6:.3f} ms · {t['bytes'] / 1024:.1f} KiB · writes {delta:+.1f}%</p>"
            page += "</details>"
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
