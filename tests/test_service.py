import os
import secrets
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
from fastapi.testclient import TestClient

from querylens.api import create_app

base = "/api/v1"


def login(c, role):
    res = c.post(
        base + "/auth/token",
        json={"username": role, "password": os.environ[f"QL_{role.upper()}_PASSWORD"]},
    )
    assert res.status_code == 200, res.text
    c.headers["Authorization"] = "Bearer " + res.json()["access_token"]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("QL_ADMIN_PASSWORD", secrets.token_hex(24))
    monkeypatch.setenv("QL_VIEWER_PASSWORD", secrets.token_hex(24))
    monkeypatch.setenv("QL_HOME", str(tmp_path))
    monkeypatch.delenv("QUERYLENS_DATABASE_URL", raising=False)
    monkeypatch.setenv("QL_SOURCES", '{"offline":"nonexistent-fixture.db"}')
    with TestClient(create_app()) as c:
        yield c


def test_service(client):
    c = client
    assert c.get(base + "/health").is_success
    assert c.get(base + "/connections").status_code == 401
    assert (
        c.post(
            base + "/auth/token", json={"username": "admin", "password": "wrong"}
        ).status_code
        == 401
    )
    login(c, "admin")
    assert c.get("/openapi.json").json()["paths"][base + "/jobs"]
    sample = c.get(base + "/ml").json()["examples"][0]
    prediction = c.post(base + "/ml/predict", json=sample["features"]).json()
    assert prediction["predicted_ns"] == pytest.approx(sample["predicted_ns"])
    observations = [{k: sample[k] for k in ("features", "actual_ns")}]
    assert c.post(base + "/ml/monitor", json=observations).json()["n"] == 1
    assert c.get(base + "/connections").json() == ["demo", "offline"]
    assert c.get(base + "/connections/offline/schema").status_code == 503
    assert c.get(base + "/connections/demo/schema").json()["tables"]
    assert (
        c.post(base + "/plans", json={"sql": "delete from orders"}).status_code == 422
    )
    stmt = {"sql": "select status from orders where order_id=?", "params": [2]}
    res = c.post(base + "/plans", json=stmt)
    assert res.is_success and res.json()["plan"]["nodes"], res.text
    assert c.post(base + "/jobs", content="x" * 132000).status_code == 413
    assert c.post(base + "/jobs", json={"source": "../db"}).status_code == 422
    assert c.post(base + "/jobs", json={"budget": -1}).status_code == 422
    assert (
        c.post(
            base + "/workloads", json={"name": "bad", "operations": [{}]}
        ).status_code
        == 422
    )
    data = {"name": "demo", "operations": [dict(stmt, id="a", frequency=10)]}
    wid = c.post(base + "/workloads", json=data).json()["id"]
    assert c.post(base + "/workloads", json=data).status_code == 409
    assert c.get(base + "/workloads").json()[0]["id"] == wid
    args = {"workload": wid, "budget": 0, "repeats": 3, "predictive": True}
    key = c.post(base + "/jobs", json=args).json()["id"]
    path = base + "/jobs/" + key
    for _ in range(200):
        state = c.get(path).json()
        if state["status"] not in ("queued", "running"):
            break
        time.sleep(0.2)
    assert state["status"] == "completed", state
    assert c.get(base + "/recommendations/" + key).json()["custom"]
    assert c.get(base + "/experiments").json()[0]["id"] == key
    assert c.get(base + "/trends?source_key=demo").json() == []
    assert (
        c.get(base + "/regressions", params={"base": key, "current": key}).json()[0][
            "flagged"
        ]
        is False
    )
    answer = c.post(
        base + "/assistant",
        json={"question": "orders columns", "query": stmt, "job": key, "baseline": key},
    )
    assert answer.json()["citations"], answer.text
    assert c.post(base + "/ml/predict", json={}).status_code == 422
    login(c, "viewer")
    assert c.get(base + "/experiments/" + key).status_code == 404
    assert c.post(base + "/jobs", json=args).status_code == 403
    assert c.get(base + "/workloads").json() == []


def test_cancel_timeout(client):
    c = client
    login(c, "admin")
    path = base + "/jobs/" + c.post(base + "/jobs", json={}).json()["id"]
    assert c.post(path + "/cancel").is_success
    c.app.state.scheduler.timeout = 0
    assert c.post(path + "/retry").is_success
    for _ in range(60):
        time.sleep(0.15)
        if c.get(path).json()["status"] == "timed_out":
            break
    assert c.get(path).json()["status"] == "timed_out"
    for _ in range(11):
        res = c.post(base + "/auth/token", json={})
    assert res.status_code == 429


def test_recovery_and_backpressure(tmp_path, monkeypatch):
    from sqlalchemy import select

    from querylens.persistence import Job, User

    monkeypatch.setenv("QL_HOME", str(tmp_path))
    monkeypatch.delenv("QUERYLENS_DATABASE_URL", raising=False)
    monkeypatch.setenv("QL_ADMIN_PASSWORD", secrets.token_hex(24))
    monkeypatch.delenv("QL_VIEWER_PASSWORD", raising=False)
    monkeypatch.setenv("QL_SOURCES", "{}")
    app = create_app()
    with app.state.scheduler.db.session() as session:
        actor = session.scalar(select(User).filter_by(username="admin"))
        old = Job(owner_id=actor.id, status="running", settings={}, attempts=1)
        session.add(old)
    with TestClient(app) as c:
        login(c, "admin")
        assert c.get(base + "/jobs/" + old.id).json()["error"] == "interrupted"
        queued = [
            c.post(base + "/jobs", json={"repeats": 99}).json()["id"] for _ in range(4)
        ]
        assert c.post(base + "/jobs", json={}).status_code == 429
        for jid in reversed(queued):
            assert c.post(base + "/jobs/" + jid + "/cancel").is_success
        c.headers["Authorization"] = "Bearer invalid"
        assert c.get(base + "/jobs").status_code == 401
