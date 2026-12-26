"""Local service factory. Run one ASGI scheduler per application database."""

import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from . import ml
from .adapters import open_adapter
from .analysis import analyze, duplicate_groups, plan_graph, rewrite
from .database import generate
from .jobs import Scheduler
from .persistence import (
    AuditEvent,
    Connection,
    Database,
    Experiment,
    Job,
    User,
    Workload,
)
from .reporting import regressions
from .security import Security
from .workload import load_workload

PREFIX = "/api/v1"
Name = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Body):
    username: Name
    password: SecretStr = Field(min_length=1, max_length=256)


class Statement(Body):
    source: Name = "demo"
    sql: str = Field(min_length=1, max_length=8192)
    params: list[str | int | FiniteFloat | None] = Field(
        default_factory=list, max_length=100
    )


class Batch(Body):
    name: Name
    operations: list[dict] = Field(min_length=1, max_length=64)


class Run(Body):
    source: Name = "demo"
    workload: Name | None = None
    repeats: int = Field(default=7, ge=3, le=99)
    warmup: int = Field(default=2, ge=1, le=10)
    predictive: bool = False
    budget: int = Field(default=1048576, ge=0, le=2**27)
    max_write: FiniteFloat = Field(default=100, ge=0, le=1000)
    profile: Literal["mixed", "read", "write"] = "mixed"


class Question(Body):
    baseline: Name | None = None
    source: Name = "demo"
    question: str = Field(min_length=1, max_length=512)
    query: Statement | None = None
    job: Name | None = None


class Observation(Body):
    features: dict[str, FiniteFloat]
    actual_ns: FiniteFloat = Field(gt=0)


def create_app():
    home = Path(os.getenv("QL_HOME", ".querylens")).resolve()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = Database(os.getenv("QUERYLENS_DATABASE_URL", f"sqlite:///{home / 'state.db'}"))
    if db.engine.dialect.name == "sqlite":
        db.create()
    sources = json.loads(os.getenv("QL_SOURCES", "{}"))
    demo = home / "demo.db"
    if not demo.exists():
        generate(demo, n=1000)
    sources["demo"] = str(demo)
    models = Path(os.getenv("QL_MODELS", "results/ml"))
    security = Security(db, os.getenv("QL_JWT_SECRET", secrets.token_hex(32)))
    scheduler = Scheduler(db, home, sources)
    with db.session() as s:
        for role in ("admin", "viewer"):
            if s.scalar(select(User).filter_by(username=role)):
                continue
            pw = os.getenv("QL_" + role.upper() + "_PASSWORD")
            if role == "viewer" and not pw:
                continue
            if not pw or not 12 <= len(pw) <= 256:
                raise ValueError(
                    "Set a 12–256 character bootstrap password for " + role
                )
            s.add(
                User(username=role, password_hash=security.hasher.hash(pw), role=role)
            )
        s.flush()
        for account in s.scalars(select(User)):
            for key in sources:
                if not s.scalar(
                    select(Connection).filter_by(owner_id=account.id, name=key)
                ):
                    s.add(Connection(owner_id=account.id, name=key, source_key=key))

    @asynccontextmanager
    async def lifespan(app):
        scheduler.start()
        try:
            yield
        finally:
            scheduler.close()
            db.close()

    app = FastAPI(
        title="QueryLens",
        version="3.0.0.dev0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.scheduler = scheduler
    app.middleware("http")(security.guard)
    auth = Depends(security.user)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid request fields"}, 422)

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc):
        return JSONResponse({"detail": "Record conflict"}, 409)

    def admin(user=auth):
        if user.role != "admin":
            raise HTTPException(403, "Administrator required")
        return user

    privileged = Depends(admin)

    def source(key):
        if key not in sources:
            raise HTTPException(404, "Unknown connection")
        return sources[key]

    def owned(s, model, key, user):
        item = s.get(model, key)
        if not item or item.owner_id != user.id:
            raise HTTPException(404, "Unknown record")
        return item

    def result(key, user):
        with db.session() as s:
            job = owned(s, Job, key, user)
            if job.status != "completed":
                raise HTTPException(409, "No completed experiment")
            return s.scalar(select(Experiment.summary).filter_by(job_id=key))

    @app.get(PREFIX + "/health")
    def health():
        with db.session() as s:
            s.execute(select(1))
        if not scheduler.thread.is_alive():
            raise HTTPException(503, "Worker unavailable")
        return {"status": "ready"}

    @app.post(PREFIX + "/auth/token")
    def login(body: Login):
        return security.login(body.username, body.password.get_secret_value())

    @app.get(PREFIX + "/connections")
    def connections(user=auth):
        with db.session() as s:
            return [
                c.name
                for c in s.scalars(
                    select(Connection)
                    .filter_by(owner_id=user.id)
                    .order_by(Connection.name)
                )
                if c.source_key in sources
            ]

    @app.get(PREFIX + "/connections/{key}/schema")
    def schema(key: str, user=auth):
        url = source(key)
        try:
            with open_adapter(url) as adapter:
                return adapter.schema()
        except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
            raise HTTPException(503, "Source unavailable") from None

    @app.post(PREFIX + "/plans")
    def plans(body: Statement, user=privileged):
        url = source(body.source)
        try:
            with open_adapter(url) as adapter:
                info = analyze(body.sql, adapter.dialect)
                plan = adapter.explain(body.sql, body.params)
                if adapter.dialect == "postgres":
                    stack = [(plan[0]["Plan"], 0)]
                    plan = []
                    while stack:
                        node, parent = stack.pop()
                        ident = len(plan) + 1
                        plan.append(
                            {
                                "id": ident,
                                "parent": parent,
                                "detail": node["Node Type"]
                                + " "
                                + node.get("Relation Name", ""),
                                "cost": node.get("Total Cost"),
                            }
                        )
                        stack.extend(
                            (child, ident) for child in reversed(node.get("Plans", []))
                        )
                info["plan"] = plan_graph(plan)
                if adapter.dialect == "sqlite":
                    info["rewrite"] = rewrite(Path(url), body.sql, body.params)
            return info
        except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
            raise HTTPException(
                422, "Check read-only SQL, source and parameters"
            ) from None

    @app.post(PREFIX + "/workloads", status_code=201)
    def save(body: Batch, user=privileged):
        with TemporaryDirectory(dir=home) as folder:
            path = Path(folder) / "input.json"
            path.write_text(json.dumps(body.operations), encoding="utf8")
            try:
                groups = duplicate_groups(load_workload(path))
            except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
                raise HTTPException(422, "Invalid workload") from None
        with db.session() as s:
            item = Workload(owner_id=user.id, **body.model_dump())
            s.add(item)
            s.add(AuditEvent(actor_id=user.id, action="workload created"))
            s.flush()
            return {"id": item.id, "duplicates": groups}

    @app.get(PREFIX + "/workloads")
    def workloads(
        user=auth, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)
    ):
        with db.session() as s:
            return [
                {"id": w.id, "name": w.name, "operations": w.operations}
                for w in s.scalars(
                    select(Workload)
                    .filter_by(owner_id=user.id)
                    .order_by(Workload.name)
                    .offset(offset)
                    .limit(limit)
                )
            ]

    def serialize(j):
        return {
            "id": j.id,
            "status": j.status,
            "settings": j.settings,
            "error": j.error,
            "created_at": j.created_at,
            "attempts": j.attempts,
        }

    def capacity(s):
        if (
            s.scalar(
                select(func.count())
                .select_from(Job)
                .where(Job.status.in_(["queued", "running"]))
            )
            >= 4
        ):
            raise HTTPException(429, "Queue full")

    @app.post(PREFIX + "/jobs", status_code=202)
    def submit(body: Run, user=privileged):
        if (
            "://" in source(body.source)
            or (body.source != "demo" and not body.workload)
            or (body.workload and body.profile != "mixed")
        ):
            raise HTTPException(
                422,
                "Use a SQLite path and supply a mixed custom workload for external files",
            )
        with scheduler.lock, db.session() as s:
            capacity(s)
            if body.workload:
                owned(s, Workload, body.workload, user)
            if s.scalar(select(func.count()).select_from(Job)) >= 200:
                raise HTTPException(409, "Archive jobs before submitting more")
            job = Job(owner_id=user.id, settings=body.model_dump())
            s.add(job)
            s.flush()
            s.add(AuditEvent(actor_id=user.id, action="queued " + job.id))
            return serialize(job)

    @app.get(PREFIX + "/jobs")
    def jobs(
        user=auth,
        status: str | None = None,
        limit: int = Query(30, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        stmt = select(Job).filter_by(owner_id=user.id)
        if status:
            stmt = stmt.filter_by(status=status)
        with db.session() as s:
            return [
                serialize(j)
                for j in s.scalars(
                    stmt.order_by(Job.created_at.desc()).offset(offset).limit(limit)
                )
            ]

    @app.get(PREFIX + "/jobs/{key}")
    def inspect(key: str, user=auth):
        with db.session() as s:
            return serialize(owned(s, Job, key, user))

    @app.post(PREFIX + "/jobs/{key}/{action}")
    def change(key: str, action: Literal["cancel", "retry"], user=privileged):
        with scheduler.lock, db.session() as s:
            job = owned(s, Job, key, user)
            if action == "cancel" and job.status in ("queued", "running"):
                job.status = "cancelled"
            elif (
                action == "retry"
                and job.status
                in ("failed", "timed_out", "timeout", "interrupted", "cancelled", "memory_limit")
                and job.attempts < 3
            ):
                capacity(s)
                job.status, job.error = "queued", None
            else:
                raise HTTPException(409, "Invalid job transition")
            s.add(AuditEvent(actor_id=user.id, action=action + " " + key))
            return serialize(job)

    @app.get(PREFIX + "/experiments")
    def experiments(
        user=auth, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)
    ):
        return jobs(user, "completed", limit, offset)

    @app.get(PREFIX + "/experiments/{key}")
    def experiment(key: str, user=auth):
        return result(key, user)

    @app.get(PREFIX + "/recommendations/{key}")
    def recommendations(key: str, user=auth):
        return result(key, user)["verification"]

    @app.get(PREFIX + "/trends")
    def trend(source_key: Name, user=auth, window: int = Query(3, ge=2, le=10)):
        from .monitoring import trends

        records = [
            j
            for j in jobs(user, "completed", 100, 0)
            if j["settings"]["source"] == source_key
        ][:12]
        return trends(
            ((j["id"], result(j["id"], user)) for j in reversed(records)), window
        )

    @app.get(PREFIX + "/regressions")
    def compare(base: str, current: str, user=auth):
        try:
            return regressions(result(base, user), result(current, user))
        except ValueError:
            raise HTTPException(409, "Incompatible studies") from None

    @app.get(PREFIX + "/ml")
    def evaluation(user=auth):
        try:
            return ml.report(models)
        except OSError:
            raise HTTPException(503, "No model evaluation available") from None

    @app.post(PREFIX + "/ml/predict")
    def estimate(features: dict[str, FiniteFloat], user=auth):
        if set(features) != set(ml.FEATURES) or any(
            abs(v) > 1e12 for v in features.values()
        ):
            raise HTTPException(422, "Invalid feature vector")
        try:
            return ml.predict(models, features)
        except ValueError:
            raise HTTPException(422, "Invalid vector or model") from None
        except OSError:
            raise HTTPException(503, "No validated model available") from None

    @app.post(PREFIX + "/ml/monitor")
    def monitor(
        rows: Annotated[list[Observation], Field(min_length=1, max_length=200)],
        user=auth,
    ):
        try:
            return ml.monitor(models, [row.model_dump() for row in rows])
        except ValueError:
            raise HTTPException(422, "Invalid observation") from None
        except OSError:
            raise HTTPException(503, "No validated model available") from None

    @app.post(PREFIX + "/assistant")
    def assistant(body: Question, user=privileged):
        from .assistant import answer

        stmt = body.query
        analysis = plans(stmt, user) if stmt else {}
        if body.baseline and body.job:
            changes = compare(body.baseline, body.job, user)
            analysis["regressions"] = sorted(
                changes, key=lambda r: r["regression_pct"], reverse=True
            )
        return answer(
            body.question,
            schema(stmt.source if stmt else body.source, user),
            analysis,
            result(body.job, user) if body.job else {},
        )

    app.mount(
        "/", StaticFiles(directory=Path(__file__).with_name("console"), html=True)
    )
    return app
