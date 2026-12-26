"""Exercise a disposable Compose project on localhost with one image build."""

import os
import secrets
import subprocess
import time

import httpx


def main():
    if not __debug__:
        raise RuntimeError("Smoke checks require Python assertions")
    env = dict(os.environ)
    for key in ["QL_DB_ROOT", "QL_DB_APP", "QL_JWT_SECRET", "QL_ADMIN_PASSWORD"]:
        env[key] = secrets.token_hex(32)
    project = "qlcheck" + secrets.token_hex(5)
    env.update(
        COMPOSE_PROJECT_NAME=project,
        COMPOSE_PARALLEL_LIMIT="1",
        COMPOSE_FILE="compose.yaml",
        COMPOSE_DISABLE_ENV_FILE="1",
    )
    print("Isolated project", project, flush=True)

    def docker(*args, capture=False):
        result = subprocess.run(
            ["docker", *args],
            env=env,
            check=True,
            timeout=600
            if args[:2] in (("compose", "up"), ("compose", "build"))
            else 90,
            capture_output=capture,
            text=True,
        )
        print("docker", *args[:3], "exit", result.returncode, flush=True)
        return result.stdout

    def compose(*args):
        docker("compose", *args)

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
        compose("build", "api")
        # Both services use the same Dockerfile and build context.
        docker("tag", project + "-api", project + "-migrate")
        compose("up", "-d")
        compose("ps")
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
            tables = (
                client.get("connections/demo/schema")
                .raise_for_status()
                .json()["tables"]
            )
            assert tables
            print(
                "Health OK, anonymous 401, authenticated schema tables:",
                len(tables),
                flush=True,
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
            print("Benchmark completed", job, flush=True)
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
        compose("down", "-v", "--remove-orphans")
        for resource in ("container", "volume", "network"):
            flags = "-aq" if resource == "container" else "-q"
            remaining = docker(
                resource,
                "ls",
                flags,
                "--filter",
                "label=com.docker.compose.project=" + project,
                capture=True,
            )
            if remaining.strip():
                raise RuntimeError(f"Residual {resource} resources for {project}")
        print("No project containers, volumes or networks remain", flush=True)


if __name__ == "__main__":
    main()
