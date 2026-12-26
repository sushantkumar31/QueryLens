"""Single-scheduler deployment. Each study runs in a killable interpreter."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select

from .persistence import AuditEvent, Experiment, Job, Workload


class Scheduler:
    def __init__(self, db, home, sources, timeout=120):
        self.db, self.home, self.sources, self.timeout = db, home, sources, timeout
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def start(self):
        with self.db.session() as s:
            for job in s.scalars(select(Job).filter_by(status="running")):
                job.status, job.error = "failed", "interrupted"
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join()

    def loop(self):
        while not self.stop.wait(0.2):
            try:
                with self.lock, self.db.session() as s:
                    job = s.scalar(
                        select(Job)
                        .filter_by(status="queued")
                        .order_by(Job.created_at)
                        .limit(1)
                    )
                    if not job:
                        continue
                    job.status = "running"
                    job.attempts += 1
                    key = job.settings.get("workload")
                    ops = s.get(Workload, key).operations if key else None
            except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
                self.stop.wait(2)
                continue
            try:
                status, summary = self.run(job, ops)
            except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
                status, summary = "failed", None
            while True:
                try:
                    with self.lock, self.db.session() as s:
                        row = s.get(Job, job.id)
                        if row.status == "running":
                            row.status = status
                            if summary is not None:
                                s.add(Experiment(job_id=row.id, summary=summary))
                            else:
                                row.error = status
                            s.add(
                                AuditEvent(
                                    actor_id=row.owner_id, action=f"{row.id} {status}"
                                )
                            )
                    break
                except Exception:  # noqa: BLE001 - isolate untrusted input and redact driver errors
                    if self.stop.wait(2):
                        return

    def run(self, job, ops):
        import psutil

        from .reporting import load

        options = dict(job.settings)
        if options.pop("predictive", False):
            options["model_registry"] = os.getenv("QL_MODELS", "results/ml")
        source = self.sources[options.pop("source")]
        options.pop("workload", None)
        with TemporaryDirectory(dir=self.home) as tmp:
            path = Path(tmp)
            (path / "input.json").write_text(
                json.dumps([str(source), options, ops]), encoding="utf8"
            )
            deadline = time.monotonic() + self.timeout
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG", "WINDIR"}
            }
            env.update(TEMP=tmp, TMP=tmp, TMPDIR=tmp)
            with subprocess.Popen(
                [sys.executable, "-m", "querylens.jobs", tmp],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ) as child:
                try:
                    while child.poll() is None:
                        if self.stop.wait(0.15):
                            return "interrupted", None
                        if time.monotonic() > deadline:
                            return "timed_out", None
                        try:
                            if (
                                psutil.Process(child.pid).memory_info().rss
                                > 512 * 1024**2
                            ):
                                return "memory_limit", None
                        except psutil.NoSuchProcess:
                            continue
                        with self.db.session() as s:
                            if s.get(Job, job.id).status != "running":
                                return "cancelled", None
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait()
            if (
                child.returncode
                or (path / "out/results.json").stat().st_size > 8 * 1024**2
            ):
                return "failed", None
            return "completed", load(path / "out")


if __name__ == "__main__":
    from .study import study

    root = Path(sys.argv[1])
    source, options, ops = json.loads((root / "input.json").read_text(encoding="utf8"))
    if ops:
        workload = root / "ops.json"
        workload.write_text(json.dumps(ops), encoding="utf8")
        options["workload_path"] = workload
    study(Path(source), root / "out", max_rows=10000, **options)
