"""Application state. Never bind the metadata to a benchmark source."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: uuid4().hex)


class Timestamp:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class User(Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]


class Connection(Base):
    __tablename__ = "connections"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    name: Mapped[str]
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    source_key: Mapped[str]


class Workload(Base):
    __tablename__ = "workloads"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    name: Mapped[str]
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    operations: Mapped[list[dict]] = mapped_column(JSON)


class Job(Timestamp, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_owner_time", "owner_id", "created_at"),
        Index("ix_jobs_queue", "status", "created_at"),
        CheckConstraint("attempts >= 0", name="nonnegative_attempts"),
    )
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(default="queued")
    settings: Mapped[dict] = mapped_column(JSON)
    error: Mapped[str | None]
    attempts: Mapped[int] = mapped_column(default=0)


class Experiment(Base):
    __tablename__ = "experiments"
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), unique=True)
    summary: Mapped[dict] = mapped_column(JSON)


class AuditEvent(Timestamp, Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_actor_time", "actor_id", "created_at"),)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str]


def _sqlite_connect(db, _record):
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=5000")


def driver_url(url: str):
    parsed = make_url(url)
    if parsed.drivername in {"postgres", "postgresql", "postgresql+psycopg"}:
        return parsed.set(drivername="postgresql+psycopg")
    if parsed.drivername != "sqlite":
        raise ValueError("Expected a SQLite or PostgreSQL URL")
    return parsed


class Database:
    def __init__(self, url: str):
        target = driver_url(url)
        options: dict[str, Any] = {}
        if target.drivername == "sqlite" and target.database in (None, "", ":memory:"):
            options.update(
                poolclass=StaticPool, connect_args={"check_same_thread": False}
            )
        self.engine = create_engine(
            target, pool_pre_ping=True, hide_parameters=True, **options
        )
        if target.drivername == "sqlite":
            event.listen(self.engine, "connect", _sqlite_connect)

    def create(self) -> None:
        if self.engine.dialect.name != "sqlite":
            raise ValueError("Use Alembic migrations for PostgreSQL")
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        with Session(self.engine, expire_on_commit=False) as session, session.begin():
            yield session

    def close(self) -> None:
        self.engine.dispose()
