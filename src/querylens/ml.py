"""Data-only, content-addressed Ridge registry. The registry directory is admin-owned."""

import hashlib
import json
import math
import re
from pathlib import Path
from statistics import mean

FEATURES = (
    "rows",
    "distinct_keys",
    "selectivity",
    "scan_rows",
    "lookup_rows",
    "search",
    "covering",
    "temp_sort",
    "joins",
    "predicates",
    "write",
    "frequency",
    "indexes",
    "key_columns",
)


def report(root):
    return json.loads((Path(root) / "evaluation.json").read_text())


def encode(value):
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, indent=2) + "\n"
    ).encode()


def register(root, model):
    raw = encode(model)
    version = hashlib.sha256(raw).hexdigest()
    path = Path(root) / "models" / (version + ".json")
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(raw)
    return version


def load(root, version):
    if not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("Invalid version")
    raw = (Path(root) / "models" / (version + ".json")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != version:
        raise ValueError("Model checksum failed")
    model = json.loads(raw)
    if model["features"] != list(FEATURES):
        raise ValueError("Incompatible feature schema")
    for name in ("center", "scale", "coef", "min", "max"):
        values = model[name]
        if len(values) != len(FEATURES) or not all(math.isfinite(v) for v in values):
            raise ValueError("Invalid coefficients")
    if min(model["scale"]) <= 0 or not math.isfinite(model["bias"]):
        raise ValueError("Invalid scale or bias")
    return model


def activate(root, version=None):
    """Operator action only. With no version, restore the last active release."""
    path = Path(root) / "active.json"
    state = json.loads(path.read_text()) if path.exists() else {}
    version = version or state.get("previous")
    if not version:
        raise ValueError("No previous model")
    model = load(root, version)
    if not 0 <= model["validation_mae_ns"] < model["baseline_mae_ns"] < math.inf:
        raise ValueError("Validation must beat median baseline")
    if state.get("version") != version:
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(encode({"version": version, "previous": state.get("version")}))
        tmp.replace(path)


def score(model, features):
    if set(features) != set(FEATURES) or any(
        type(v) not in (int, float) or not 0 <= v <= 1e15 for v in features.values()
    ):
        raise ValueError("Supply finite nonnegative numeric features")
    if (
        any(
            features[k] not in (0, 1)
            for k in ("search", "covering", "temp_sort", "write")
        )
        or features["selectivity"] > 1
    ):
        raise ValueError("Invalid flags or selectivity")
    terms = {}
    drift = []
    for i, k in enumerate(FEATURES):
        v = features[k]
        terms[k] = (v - model["center"][i]) / model["scale"][i] * model["coef"][i]
        if not model["min"][i] <= v <= model["max"][i]:
            drift.append(k)
    return {
        "predicted_ns": max(1.0, model["bias"] + sum(terms.values())),
        "bias_ns": model["bias"],
        "contributions": terms,
        "drift": drift,
    }


def predict(root, features):
    version = json.loads((Path(root) / "active.json").read_text())["version"]
    return dict(version=version, **score(load(root, version), features))


def monitor(root, rows):
    """Compare a labeled batch with the promoted model's validation error."""
    version = json.loads((Path(root) / "active.json").read_text())["version"]
    model = load(root, version)
    errors = []
    flags = []
    for row in rows:
        prediction = score(model, row["features"])
        if not 0 < row["actual_ns"] < math.inf:
            raise ValueError("Invalid observed latency")
        errors.append(abs(prediction["predicted_ns"] - row["actual_ns"]))
        flags.append(bool(prediction["drift"]))
    if not errors:
        raise ValueError("Expected labeled observations")
    return {
        "version": version,
        "n": len(errors),
        "mae_ns": mean(errors),
        "out_of_range_fraction": mean(flags),
        "error_alert": mean(errors) > 1.25 * model["validation_mae_ns"],
    }
