import json
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql

from querylens.api import create_app
from scripts.postgres_experiment import disposable_cluster

with disposable_cluster(Path(sys.argv[1])) as db, tempfile.TemporaryDirectory() as home:
    urls = {}
    for role, name in [("metadata_owner", "app"), ("reader", "postgres")]:
        password = secrets.token_hex(20)
        db.execute(
            sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(password)
            )
        )
        urls[name] = f"postgresql://{role}:{password}@127.0.0.1:{db.info.port}/{name}"
    db.execute("CREATE DATABASE app OWNER metadata_owner")
    db.execute("CREATE TABLE inventory(sku int primary key, title text)")
    db.execute("INSERT INTO inventory VALUES(1, 'book')")
    db.execute("GRANT SELECT ON inventory TO reader")
    password = secrets.token_hex(24)
    os.environ.update(
        QUERYLENS_DATABASE_URL=urls["app"],
        QL_ADMIN_PASSWORD=password,
        QL_SOURCES=json.dumps({"pg": urls["postgres"]}),
        QL_HOME=home,
        QL_VIEWER_PASSWORD="",
        QL_JWT_SECRET=secrets.token_hex(32),
    )
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "head")
    command.check(cfg)
    with TestClient(create_app()) as client:

        def call(path, payload=None):
            r = (
                client.get("/api/v1/" + path)
                if payload is None
                else client.post("/api/v1/" + path, json=payload)
            )
            r.raise_for_status()
            return r.json()

        token = call("auth/token", {"username": "admin", "password": password})
        client.headers.update({"Authorization": "Bearer " + token["access_token"]})
        print("login ok")
        schema = call("connections/pg/schema")
        assert schema["tables"][0]["name"] == "inventory"
        print("schema", schema["dialect"])
        print(
            "plan",
            call(
                "plans",
                {
                    "source": "pg",
                    "sql": "select title from inventory where sku=?",
                    "params": [1],
                },
            )["plan"],
        )
        job = call("jobs", {"repeats": 3, "warmup": 1, "source": "demo"})
        for _ in range(70):
            time.sleep(0.6)
            job = call("jobs/" + job["id"])
            if job["status"] not in ("queued", "running"):
                break
        print("status", job["status"])
        assert job["status"] == "completed"
        assert "verification" in call("experiments/" + job["id"])
        print("experiment retrieved")
print("cluster stopped")
