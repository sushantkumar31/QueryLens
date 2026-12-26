"""Training dependencies are isolated from model serving."""

import hashlib
import json
import sqlite3
import tracemalloc
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import sklearn
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.feature_selection import VarianceThreshold
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor
from threadpoolctl import threadpool_limits

from .ml import FEATURES, encode, register, score
from .ml_study import collect, optimize


def split(rows):
    groups = {}
    seen = set()
    for name in ("train", "validation", "test"):
        subset = [r for r in rows if r["split"] == name]
        keys = {
            (k, str(r[k])) for r in subset for k in ("template", "snapshot", "config")
        }
        if seen & keys:
            raise ValueError("Groups overlap across partitions")
        seen.update(keys)
        x = np.asarray(
            [[r["features"].get(k, np.nan) for k in FEATURES] for r in subset], float
        )
        y = np.asarray([r["actual_ns"] for r in subset], float)
        if (
            len(y) < 2
            or np.any(y <= 0)
            or not np.isfinite(y).all()
            or np.isinf(x).any()
        ):
            raise ValueError("Invalid observations")
        groups[name] = (x, y)
    return groups


def fit(rows, digest):
    data = split(rows)
    x, y = data["train"]
    xv, yv = data["validation"]
    xt, yt = data["test"]
    prep = make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True),
        VarianceThreshold(),
        StandardScaler(),
    )
    z = prep.fit_transform(x)
    zv, zt = prep.transform(xv), prep.transform(xt)
    keep = prep[1].get_support()
    clusters = KMeans(n_clusters=3, random_state=42, n_init=10).fit_predict(z)
    summary = {
        "dataset": digest,
        "sqlite": sqlite3.sqlite_version,
        "sklearn": sklearn.__version__,
        "split_sizes": {k: len(v[1]) for k, v in data.items()},
        "train_latency_quantiles_ns": np.quantile(y, [0, 0.25, 0.5, 0.75, 1]).tolist(),
        "clusters": [
            {
                "cluster": i,
                "count": int(sum(clusters == i)),
                "median_ns": float(np.median(y[clusters == i])),
            }
            for i in range(3)
        ],
        "pca_variance": PCA().fit(z).explained_variance_ratio_.tolist(),
        "models": [],
    }
    estimators = {
        "median": [DummyRegressor(strategy="median")],
        "linear": [LinearRegression()],
        "ridge": [Ridge(alpha=a) for a in (0.1, 1, 10, 100)],
        "tree": [DecisionTreeRegressor(max_depth=d, random_state=42) for d in (3, 6)],
        "forest": [
            RandomForestRegressor(
                max_depth=d, n_estimators=32, random_state=42, n_jobs=1
            )
            for d in (3, 6)
        ],
        "boosting": [
            GradientBoostingRegressor(max_depth=d, n_estimators=32, random_state=42)
            for d in (2, 3)
        ],
    }
    for name, options in estimators.items():
        trials = []
        for estimator in options:
            tracemalloc.start()
            start = perf_counter()
            estimator.fit(z, y)
            duration = (perf_counter() - start) * 1000
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            trials.append(
                {
                    "params": str(estimator),
                    "validation_mae_ns": float(
                        mean_absolute_error(yv, estimator.predict(zv).clip(1))
                    ),
                    "train_ms": duration,
                    "peak_python_bytes": peak,
                }
            )
        i = min(range(len(options)), key=lambda j: trials[j]["validation_mae_ns"])
        best = options[i]
        start = perf_counter()
        pred = best.predict(zt).clip(1)
        inference = (perf_counter() - start) * 1e6 / len(yt)
        summary["models"].append(
            dict(
                name=name,
                mae_ns=float(mean_absolute_error(yt, pred)),
                rmse_ns=float(mean_squared_error(yt, pred) ** 0.5),
                r2=float(r2_score(yt, pred)),
                inference_us=inference,
                abs_error_quantiles_ns=np.quantile(
                    abs(pred - yt), [0.5, 0.9, 0.95, 1]
                ).tolist(),
                tuning=trials,
                **trials[i],
            )
        )
        if name == "ridge":
            center = np.zeros(len(FEATURES))
            scale = np.ones(len(FEATURES))
            coef = np.zeros(len(FEATURES))
            center[keep], scale[keep], coef[keep] = (
                prep[2].mean_,
                prep[2].scale_,
                best.coef_,
            )
            model = {
                "features": list(FEATURES),
                "center": center.tolist(),
                "scale": scale.tolist(),
                "coef": coef.tolist(),
                "bias": float(best.intercept_),
                "min": np.nanmin(x, axis=0).tolist(),
                "max": np.nanmax(x, axis=0).tolist(),
                "validation_mae_ns": trials[i]["validation_mae_ns"],
                "baseline_mae_ns": summary["models"][0]["validation_mae_ns"],
                "dataset": digest,
            }
            summary["feature_importance"] = dict(zip(FEATURES, abs(coef).tolist()))
            summary["examples"] = [
                dict(
                    actual_ns=r["actual_ns"],
                    features=r["features"],
                    **score(model, r["features"]),
                )
                for r in rows
                if r["split"] == "test"
            ]
            np.testing.assert_allclose(
                pred, [r["predicted_ns"] for r in summary["examples"]], atol=1e-6
            )
    return model, summary


def train(root, tracking=True, replay=None):
    root = Path(root)
    root.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as tmp, threadpool_limits(limits=1):
        rows = (
            json.loads(Path(replay).read_text()) if replay else list(collect(Path(tmp)))
        )
        raw = encode(rows)
        digest = hashlib.sha256(raw).hexdigest()
        dataset = root / (digest + ".json")
        dataset.write_bytes(raw)
        model, summary = fit(rows, digest)
        summary["version"] = register(root, model)
        summary["optimization"] = optimize(Path(tmp), model)
    path = root / "evaluation.json"
    path.write_bytes(encode(summary))
    if tracking:
        track(path, summary)
    return summary


def track(path, summary):
    import mlflow

    Path("reports").mkdir(exist_ok=True)
    mlflow.set_tracking_uri("sqlite:///reports/mlflow.db")
    mlflow.set_experiment("querylens-transfer")
    with mlflow.start_run() as run:
        mlflow.log_params(
            {k: summary[k] for k in ("dataset", "version", "sqlite", "sklearn")}
        )
        for row in summary["models"]:
            mlflow.log_metrics(
                {
                    row["name"] + "_" + k: row[k]
                    for k in ("mae_ns", "rmse_ns", "r2", "validation_mae_ns")
                }
            )
        mlflow.log_artifact(str(path))
        version = summary["version"]
        artifact = Path(path).parent / "models" / (version + ".json")
        mlflow.log_artifact(str(artifact), artifact_path="ridge")
        client = mlflow.MlflowClient()
        name = "querylens-ridge"
        if not client.search_registered_models(filter_string=f"name = '{name}'"):
            client.create_registered_model(name)
        registered = client.create_model_version(
            name, source=mlflow.get_artifact_uri("ridge"), run_id=run.info.run_id,
            tags={"sha256": version, "dataset": summary["dataset"]},
        )
        print("MLflow run", run.info.run_id, "registry version", registered.version)
