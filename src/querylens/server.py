"""Local-only dashboard. Serve explicit assets and generated reports, never arbitrary paths."""

import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .database import generate
from .study import study

ASSETS = Path(__file__).with_name("web")
FILES = {
    "index.html": "text/html",
    "style.css": "text/css",
    "app.js": "text/javascript",
}
LIMITS = {
    "orders": (100, 100000),
    "seed": (0, 2147483647),
    "budget": (0, 104857600),
    "max_write": (0, 1000),
    "repeats": (3, 50),
}


def validate(options):
    if not isinstance(options, dict) or set(options) != set(LIMITS) | {
        "skew",
        "exhaustive",
    }:
        raise ValueError("Invalid settings")
    for key, (low, high) in LIMITS.items():
        value = options[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} must be an integer between {low} and {high}")
    if any(type(options[k]) is not bool for k in ("skew", "exhaustive")):
        raise ValueError("Invalid flags")


class Dashboard(HTTPServer):
    def __init__(self, port, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe()
        self.state = {"status": "idle"}
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"

    def execute(self, options, run):
        try:
            with TemporaryDirectory() as tmp:
                path = Path(tmp) / "orders.db"
                generate(path, options["orders"], options["seed"], options["skew"])
                self.state = {
                    "status": "running",
                    "phase": "Measuring and verifying indexes",
                }
                study(
                    path,
                    self.root / run,
                    budget=options["budget"],
                    max_write=options["max_write"],
                    repeats=options["repeats"],
                    suite=True,
                    exhaustive=options["exhaustive"],
                )
            self.state = {"status": "done", "run": run}
        except Exception as exc:  # noqa: BLE001 - return worker failures to the local UI
            self.state = {"status": "error", "message": str(exc)}

    def catalog(self):
        runs = []
        for folder in self.root.iterdir():
            if (
                not re.fullmatch("run-[a-f0-9]{32}", folder.name)
                or folder.resolve().parent != self.root
            ):
                continue
            file = folder / "results.json"
            if file.is_file() and file.resolve().parent == folder:
                runs.append((file.stat().st_mtime, folder.name))
        return [name for _, name in sorted(runs, reverse=True)]


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def send(self, data, code=200, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        s = self.server
        if self.headers.get("Host") != s.host:
            return self.send({}, 403)
        name = self.path[1:] or "index.html"
        if name in FILES:
            return self.send((ASSETS / name).read_bytes(), mime=FILES[name])
        if name == "catalog.json":
            return self.send({"runs": s.catalog(), "token": s.token, "state": s.state})
        if name == "status":
            return self.send(s.state)
        match = re.fullmatch(
            r"(run-[a-f0-9]{32})/(results\.json|index\.html|strategies\.csv|latencies\.csv)",
            name,
        )
        if match and match[1] in s.catalog():
            path = s.root / name
            if path.is_file() and path.resolve() == path:
                return self.send(
                    path.read_bytes(),
                    mime={
                        ".html": "text/html",
                        ".json": "application/json",
                        ".csv": "text/csv",
                    }[path.suffix],
                )
        self.send({}, 404)

    def do_POST(self):
        s = self.server
        # Unread body bytes can cause Windows to reset the socket on a 403/409.
        # Consume only bounded requests and defer JSON parsing until authorized.
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        body = self.rfile.read(size) if 0 < size <= 1024 else None
        if (
            self.path != "/run"
            or self.headers.get("Host") != s.host
            or self.headers.get("Origin") != "http://" + s.host
            or self.headers.get("X-QueryLens") != s.token
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send({}, 403)
        if s.state["status"] == "running":
            return self.send({"message": "A study is already running"}, 409)
        try:
            if body is None or len(body) != size:
                raise ValueError("Invalid request size")
            options = json.loads(body)
            validate(options)
        except (ValueError, RecursionError) as exc:
            return self.send({"message": str(exc)}, 400)
        s.state = {"status": "running", "phase": "Generating synthetic data"}
        threading.Thread(
            target=s.execute, args=(options, "run-" + uuid4().hex), daemon=False
        ).start()
        self.send({"status": "running"}, 202)


def serve(port, root):
    if not 0 <= port <= 65535:
        raise ValueError("Invalid port")
    with Dashboard(port, root) as server:
        print("Open http://" + server.host + "  (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
