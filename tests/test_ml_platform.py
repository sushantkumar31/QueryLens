import json
from pathlib import Path

import pytest

from querylens.ml import FEATURES, activate, load, monitor, predict, register, report
from querylens.ml_study import optimize

ROOT = Path(__file__).resolve().parents[1] / "results" / "ml"


def test_release_and_drift():
    study = report(ROOT)
    for row in study["examples"]:
        result = predict(ROOT, row["features"])
        assert result["predicted_ns"] == pytest.approx(row["predicted_ns"])
        assert result["predicted_ns"] == pytest.approx(
            max(1, result["bias_ns"] + sum(result["contributions"].values()))
        )
    sample = {**study["examples"][0]["features"], "rows": 10000000}
    batch = monitor(ROOT, [{"features": sample, "actual_ns": 1e14}])
    assert batch["error_alert"] and batch["out_of_range_fraction"] == 1
    for bad in (-1, float("nan"), True, "3"):
        with pytest.raises(ValueError):
            predict(ROOT, {**sample, "rows": bad})


def test_promotion_gate_and_rollback(tmp_path):
    version = report(ROOT)["version"]
    model = load(ROOT, version)
    initial = register(tmp_path, model)
    assert not (tmp_path / "active.json").exists()
    activate(tmp_path, initial)
    other = register(tmp_path, {**model, "bias": 1})
    activate(tmp_path, other)
    activate(tmp_path)
    assert json.loads((tmp_path / "active.json").read_text())["version"] == initial
    failed = register(
        tmp_path, {**model, "validation_mae_ns": model["baseline_mae_ns"]}
    )
    with pytest.raises(ValueError, match="Validation"):
        activate(tmp_path, failed)
    (tmp_path / "models" / (initial + ".json")).write_bytes(b"{}")
    with pytest.raises(ValueError, match="checksum"):
        load(tmp_path, initial)
    with pytest.raises(ValueError):
        load(tmp_path, "../file")


def test_verified_search(tmp_path):
    rows = optimize(tmp_path, load(ROOT, report(ROOT)["version"]))
    assert [row["name"] for row in rows] == ["heuristic", "greedy", "exhaustive", "ml"]
    assert rows[-1]["evaluations"] == 4 < rows[-2]["evaluations"] == 11
    for row in rows:
        assert row["indexes"] == row["verification"]["indexes"]
        assert row["weighted_ns"] > 0
        if row["indexes"]:
            assert row["verification"]["status"] == "accepted"


def test_grouped_training():
    pytest.importorskip("sklearn")
    from threadpoolctl import threadpool_limits

    from querylens.ml_training import fit, split

    digest = report(ROOT)["dataset"]
    rows = json.loads((ROOT / (digest + ".json")).read_text())
    with threadpool_limits(limits=1):
        model, summary = fit(rows, digest)
    assert len(summary["models"]) == 6 and len(summary["clusters"]) == 3
    assert model["features"] == list(FEATURES)
    for key in ("snapshot", "template", "config"):
        with pytest.raises(ValueError, match="overlap"):
            split([*rows, {**rows[-1], key: rows[0][key]}])
