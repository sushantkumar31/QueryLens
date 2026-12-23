import pytest

from querylens.monitoring import strategy_frontier, trends


def test_rollover_and_snapshot_isolation():
    def sample(i, n):
        return (
            str(i),
            {
                "meta": {
                    "snapshot_sha256": "a" if n != 999 else "b",
                    "repeats": 3,
                    "warmup": 1,
                    "storage": "memory",
                },
                "workloads": {"mixed": [{"sql": "SELECT 1"}]},
                "results": {"mixed": {"none": {"weighted_ns": n}}},
            },
        )

    changes = trends(
        [sample(i, n) for i, n in enumerate([100, 110, 999, 90, 130, 110])]
    )
    assert [r["id"] for r in changes] == ["4", "5"]
    assert changes[0]["flagged"] and not changes[1]["flagged"]
    assert changes[1]["prior_mean_ns"] == 110
    with pytest.raises(ValueError):
        trends([], window=0)


def test_four_dimensions():
    a = {"name": "a", "read_ns": 10, "write_pct": -2, "bytes": 0, "elapsed_ms": 8}
    rows = [
        a,
        {**a, "name": "b", "read_ns": 11},
        {**a, "name": "c", "read_ns": 11, "elapsed_ms": 7},
    ]
    assert strategy_frontier(rows) == ["a", "c"]
