import json
import time
import tracemalloc

from querylens.assistant import answer

schema = {
    "tables": [
        {
            "name": "orders",
            "columns": [{"name": "status"}],
            "primary_key": ["id"],
            "indexes": [],
            "rows": 12,
        }
    ]
}
info = {
    "plan": {"nodes": [{"id": 1, "detail": "SCAN orders"}]},
    "rewrite": {"status": "skipped", "reason": "No rule"},
}
study = {
    "verification": {"mixed": {"status": "inconclusive", "indexes": []}},
    "results": {"mixed": {"greedy": {"weighted_ns": 1000, "bytes": 0, "write_pct": 0}}},
}
cases = {
    "orders columns": "schema/orders",
    "plan scan": "plan/1",
    "rewrite skipped": "rewrite",
    "index recommendation": "verification/mixed",
    "greedy latency": "results/mixed/greedy",
    "lunar eclipse": None,
}


def evaluate():
    tracemalloc.start()
    report = []
    for q, target in cases.items():
        start = time.perf_counter()
        result = answer(q, schema, info, study)
        citations = result["citations"]
        ids = [c["source"] for c in citations]
        report.append(
            {
                "question": q,
                "mode": result["mode"],
                "target": target,
                "sources": ids,
                "hit": target in ids if target else not ids,
                "grounded": any(c["excerpt"] == result["answer"] for c in citations)
                if citations
                else result["answer"] == "Insufficient evidence.",
                "ms": (time.perf_counter() - start) * 1000,
            }
        )
    return {"cases": report, "peak_python_bytes": tracemalloc.get_traced_memory()[1]}


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
