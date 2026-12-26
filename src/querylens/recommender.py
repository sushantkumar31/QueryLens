from itertools import combinations
from math import ceil
from statistics import median

from .benchmark import bootstrap_ci, summarize
from .plans import candidates

# Stable report keys preserve compatibility with archived studies.
STRATEGIES = {
    "greedy": "greedy",
    "heuristic": "naive",
    "highest_frequency": "single_query",
    "exhaustive": "exhaustive",
    "ml_assisted": "predictive",
}


def verify(lab, ops, selected, budget, max_write, *, extracted=None, rounds=4):
    """Alternate order so each side runs first equally often."""
    if rounds not in range(4, 21, 2):
        raise ValueError("Verification rounds must be even, from 4 to 20")
    if not selected["indexes"]:
        return {
            "status": "no candidate",
            "indexes": [],
            "pairs": [],
            "ci95_low_pct": None,
            "ci95_high_pct": None,
        }
    pool, _ = extracted if extracted is not None else candidates(ops)
    key = tuple(sorted(i for i in pool if i.name in selected["indexes"]))
    writes = [op for op in ops if op.write]
    pairs = []
    for number in range(rounds):
        order = [(), key] if number % 2 == 0 else [key, ()]
        runs = {config: lab.fresh(config) for config in order}
        base, candidate = runs[()], runs[key]
        gain = compare(cost(base, ops), cost(candidate, ops))["improvement_pct"]
        overhead = (
            compare(cost(base, writes), cost(candidate, writes))["regression_pct"]
            if writes
            else 0.0
        )
        pairs.append(
            {
                "baseline_first": not order[0],
                "bytes": candidate["bytes"],
                "raw_ns": [
                    {
                        q: record.get("samples", [])
                        for q, record in trial["queries"].items()
                    }
                    for trial in (base, candidate)
                ],
                "baseline_ns": cost(base, ops),
                "candidate_ns": cost(candidate, ops),
                "improvement_pct": gain,
                "write_pct": overhead,
                "passed": gain > 1
                and overhead <= max_write
                and candidate["bytes"] <= budget,
            }
        )
    needed = ceil(rounds * 0.75)
    gains = [p["improvement_pct"] for p in pairs]
    summary = summarize([p["candidate_ns"] for p in pairs])
    interval = bootstrap_ci(
        [p["baseline_ns"] for p in pairs],
        [p["candidate_ns"] for p in pairs],
        paired=True,
    )
    accepted = (
        sum(row["passed"] for row in pairs) >= needed
        and median(gains) > 1
        and interval["ci95_low_pct"] >= 0
        and all(
            row["bytes"] <= budget and row["write_pct"] <= max_write for row in pairs
        )
    )
    return {
        "status": "accepted" if accepted else "inconclusive",
        "indexes": selected["indexes"] if accepted else [],
        "pairs": pairs,
        "required": needed,
        "median_gain_pct": median(gains),
        "candidate_ns": summary,
        **interval,
    }


def cost(record, ops):
    return sum(op.frequency * record["queries"][op.id]["median"] for op in ops)


def compare(base, new, *, baseline_samples=None, current_samples=None):
    if isinstance(base, (list, tuple)) and isinstance(new, (list, tuple)):
        baseline_samples, current_samples = base, new
        if not base or not new:
            raise ValueError("Expected nonempty samples")
        base, new = median(base), median(new)
    interval = {}
    if baseline_samples is not None or current_samples is not None:
        interval = bootstrap_ci(baseline_samples, current_samples)
    if base <= 0 or new <= 0:
        raise ValueError("Latencies must be positive")
    return {
        **interval,
        "improvement_pct": 100 * (base - new) / base,
        "speedup": base / new,
        "regression_pct": 100 * (new - base) / base,
    }


def prefix(a, b):
    return a.table == b.table and b.columns[: len(a.columns)] == a.columns


def evaluate(lab, ops, budget, max_write, exhaustive=False, *, extracted=None):
    pool, naive = extracted if extracted is not None else candidates(ops)
    base = lab.run(())
    writes = [op for op in ops if op.write]
    initial = cost(base, ops)
    write_base = cost(base, writes)

    def score(config):
        r = lab.run(config)
        latency = cost(r, ops)
        overhead = (
            compare(write_base, cost(r, writes))["regression_pct"] if writes else 0.0
        )
        return dict(
            indexes=r["indexes"],
            bytes=r["bytes"],
            weighted_ns=latency,
            saved_ns=initial - latency,
            write_pct=overhead,
            feasible=r["bytes"] <= budget and overhead <= max_write,
            **compare(initial, latency),
        )

    def greedy(options):
        chosen = ()
        current = score(chosen)
        while True:
            best = None
            for idx in options:
                if any(prefix(idx, j) for j in chosen):
                    continue
                trial = tuple(j for j in chosen if not prefix(j, idx)) + (idx,)
                result = score(trial)
                gain = current["weighted_ns"] - result["weighted_ns"]
                if not result["feasible"] or gain <= 0.01 * current["weighted_ns"]:
                    continue
                ratio = gain / max(1, result["bytes"] - current["bytes"])
                if best is None or ratio > best[0]:
                    best = ratio, trial, result
            if best is None:
                return current
            _, chosen, current = best

    busiest = max((op for op in ops if not op.write), key=lambda op: op.frequency)
    single = min([()] + [(i,) for i in pool], key=lambda c: cost(lab.run(c), [busiest]))
    results = {
        "none": score(()),
        "naive": score(naive),
        "single_query": score(single),
        "greedy": greedy(pool),
    }
    if exhaustive:
        if len(pool) > 8:
            raise ValueError("Exhaustive search limited to eight candidates")
        configs = (
            score(c) for k in range(len(pool) + 1) for c in combinations(pool, k)
        )
        results["exhaustive"] = min(
            (r for r in configs if r["feasible"]), key=lambda r: r["weighted_ns"]
        )
    return results


def frontier(records, ops):
    """Nondominated measured trials, minimizing time, bytes and write cost."""
    writes = [op for op in ops if op.write]
    points = [(cost(r, ops), r["bytes"], cost(r, writes)) for r in records]
    return [
        i
        for i, p in enumerate(points)
        if not any(
            q != p and all(a <= b for a, b in zip(q, p, strict=True)) for q in points
        )
    ]
