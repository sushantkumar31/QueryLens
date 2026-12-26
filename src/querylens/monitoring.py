"""Compare only like-for-like unindexed baseline runs."""

import json
import math
from collections import deque

from .recommender import compare


def trends(studies, window=3):
    if not 2 <= window <= 10:
        raise ValueError("Choose a window between 2 and 10")
    history = {}
    result = []
    for key, report in studies:
        meta = report["meta"]
        for profile, ops in report["workloads"].items():
            # Operation order, parameters, frequencies and data must match.
            group = (
                meta["snapshot_sha256"],
                profile,
                meta["repeats"],
                meta["warmup"],
                meta["storage"],
                json.dumps(ops, sort_keys=True),
            )
            previous = history.setdefault(group, deque([0], maxlen=window + 1))
            latency = report["results"][profile]["none"]["weighted_ns"]
            if len(previous) == window + 1:
                average = (previous[-1] - previous[0]) / window
                delta = 100 * (latency / average - 1)
                result.append(
                    {
                        "id": key,
                        "profile": profile,
                        "baseline_ns": latency,
                        "prior_mean_ns": average,
                        "regression_pct": delta,
                        "flagged": delta > 10,
                    }
                )
            previous.append(previous[-1] + latency)
    return result


def strategy_frontier(rows):
    """Nondominated whole strategies. Trial-level points lack independent search costs."""
    keys = ("read_ns", "write_pct", "bytes", "elapsed_ms")

    def dominates(a, b):
        return all(a[k] <= b[k] for k in keys) and any(a[k] < b[k] for k in keys)

    return [r["name"] for r in rows if not any(dominates(other, r) for other in rows)]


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
