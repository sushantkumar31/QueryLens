"""Compare only like-for-like unindexed baseline runs."""

import json
from collections import deque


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
