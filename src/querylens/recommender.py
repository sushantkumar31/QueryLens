from itertools import combinations

from .plans import candidates


def cost(record, ops):
    return sum(op.frequency * record["queries"][op.id]["median"] for op in ops)


def compare(base, new):
    return {
        "improvement_pct": 100 * (base - new) / base,
        "speedup": base / new,
        "regression_pct": 100 * (new - base) / base,
    }


def prefix(a, b):
    return a.table == b.table and b.columns[: len(a.columns)] == a.columns


def evaluate(lab, ops, budget, max_write, exhaustive=False):
    pool, naive = candidates(ops)
    base = lab.run(())
    writes = [op for op in ops if op.write]
    initial = cost(base, ops)
    write_base = cost(base, writes)

    def score(config):
        r = lab.run(config)
        latency = cost(r, ops)
        overhead = compare(write_base, cost(r, writes))["regression_pct"]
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

    single = min([()] + [(i,) for i in pool], key=lambda c: cost(lab.run(c), [ops[1]]))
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
