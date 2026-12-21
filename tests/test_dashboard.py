import json
from http.client import HTTPConnection
from threading import Thread
from time import monotonic, sleep

import pytest

from querylens.server import Dashboard, validate

SETTINGS = {
    "orders": 100,
    "seed": 42,
    "budget": 0,
    "max_write": 10,
    "repeats": 3,
    "skew": False,
    "exhaustive": False,
}


@pytest.mark.parametrize(
    "change",
    [
        {"orders": True},
        {"orders": 100001},
        {"skew": "yes"},
        {"sql": "SELECT 1"},
        {"seed": -1},
    ],
)
def test_limits(change):
    with pytest.raises(ValueError):
        validate(SETTINGS | change)


def test_local_dashboard(tmp_path):
    with Dashboard(0, tmp_path) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def request(path, headers=None):
            client = HTTPConnection(server.host, timeout=10)
            if headers is None:
                client.request("GET", path)
            else:
                client.request("POST", path, json.dumps(SETTINGS), headers)
            response = client.getresponse()
            body = response.read()
            client.close()
            return response.status, body

        try:
            for asset in ("/", "/style.css", "/app.js"):
                assert request(asset)[0] == 200
            assert request("/../pyproject.toml")[0] == 404
            token = json.loads(request("/catalog.json")[1])["token"]
            headers = {
                "Content-Type": "application/json",
                "X-QueryLens": token,
                "Origin": "http://" + server.host,
            }
            assert (
                request("/run", headers | {"Origin": "https://example.org"})[0] == 403
            )
            assert request("/run", headers | {"X-QueryLens": "invalid"})[0] == 403
            assert request("/run", headers | {"Host": "example.org"})[0] == 403
            assert request("/run", headers | {"Content-Type": "text/plain"})[0] == 403
            server.state = {"status": "running"}
            assert request("/run", headers)[0] == 409
            server.state = {"status": "idle"}
            assert request("/run", headers)[0] == 202
            end = monotonic() + 60
            while server.state["status"] == "running" and monotonic() < end:
                sleep(0.05)
            assert server.state["status"] == "done", server.state
            run = json.loads(request("/catalog.json")[1])["runs"][0]
            for file in (
                "index.html",
                "results.json",
                "strategies.csv",
                "latencies.csv",
            ):
                assert request(f"/{run}/{file}")[0] == 200
            assert request(f"/{run}/other.db")[0] == 404
        finally:
            server.shutdown()
            thread.join()
