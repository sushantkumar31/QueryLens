"""Exercise a fresh Compose project on localhost. Keep its volumes after shutdown."""

import os
import secrets
import subprocess
import time

import httpx


def main():
    env = dict(os.environ)
    for key in ["QL_DB_ROOT", "QL_DB_APP", "QL_JWT_SECRET", "QL_ADMIN_PASSWORD"]:
        env[key] = secrets.token_hex(32)
    project = "qlcheck" + secrets.token_hex(5)
    print("Isolated project", project, flush=True)

    def compose(*args):
        subprocess.run(["docker", "compose", "-p", project, *args], env=env, check=True)

    def wait_for(test, seconds=120):
        start = time.monotonic()
        while time.monotonic() - start < seconds:
            try:
                if test():
                    return
            except httpx.TransportError:
                pass
            time.sleep(1)
        raise TimeoutError("Container readiness deadline")

    try:
        compose("config", "--quiet")
        compose("up", "--build", "-d")
        with httpx.Client(
            base_url="http://127.0.0.1:8080/api/v1/", trust_env=False, timeout=8
        ) as client:

            def healthy():
                return client.get("health").is_success

            wait_for(healthy)
            assert client.get("jobs").status_code == 401
            response = client.post(
                "auth/token",
                json={"username": "admin", "password": env["QL_ADMIN_PASSWORD"]},
            )
            client.headers["Authorization"] = (
                "Bearer " + response.raise_for_status().json()["access_token"]
            )
            assert (
                client.get("connections/demo/schema")
                .raise_for_status()
                .json()["tables"]
            )
            job = (
                client.post("jobs", json={"repeats": 3, "budget": 0})
                .raise_for_status()
                .json()["id"]
            )
            wait_for(
                lambda: (
                    client.get("jobs/" + job).raise_for_status().json()["status"]
                    == "completed"
                )
            )
            before = client.get("experiments/" + job).raise_for_status().json()
            assert before["verification"]
            compose(
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "postgres",
                "-d",
                "querylens",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                "DO $$ BEGIN IF has_schema_privilege('querylens_app','public','CREATE') OR has_table_privilege('querylens_app','jobs','DELETE') THEN RAISE EXCEPTION 'unexpected privilege'; END IF; END $$;",
            )
            compose("restart", "api")
            wait_for(healthy)
            assert client.get("experiments/" + job).raise_for_status().json() == before
            print(
                "Health, access, benchmark, grants and restart persistence passed",
                flush=True,
            )
    finally:
        compose("down")


if __name__ == "__main__":
    main()
