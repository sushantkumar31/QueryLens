<!-- Generated from docs/PLATFORM.md. Maintain the canonical source in docs/. -->
# Running the engineering console

Use the [README](README.md) quick start from a trusted checkout. Python 3.12 is the tested platform runtime. The core CLI supports Python 3.11+. The Windows development host had 8 GB RAM. No GPU is used. Budget for the source, a snapshot, trial copies, indexes and journals. Use smaller than 64 MiB for the in-memory predictive path. The service monitors child RSS every 150 ms and stops jobs over 512 MiB or 120 seconds. These sampled limits can overshoot.

For Bash, run the following in an activated virtual environment.

```sh
python -m pip install -c requirements-platform.txt -e ".[platform,test]"
read -rsp 'New admin password ' QL_ADMIN_PASSWORD
export QL_ADMIN_PASSWORD
python -m uvicorn querylens.api:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --limit-concurrency 24
```

The wheel contains both browser interfaces. Keep the checkout for bundled model data, docs, migrations and reproduction scripts. A wheel-only installation can point QL_MODELS and QL_DOCS at separately reviewed copies. Without them the CLI, database explorer, standard jobs and schema retrieval remain usable. Use a single worker and disable auto-reload.

## Configuration

|Variable|Behavior|
|---|---|
|QL_HOME|Private writable directory. Defaults to .querylens with state.db and demo.db. Never put it under a public site root.|
|QL_ADMIN_PASSWORD, QL_VIEWER_PASSWORD|Create the respective account once. Viewer is optional. Restarting with a new value does not rotate an existing password.|
|QL_JWT_SECRET|Random per process by default. Supply an independent random secret of at least 32 bytes for persistence. Restart with a fresh key to invalidate sessions.|
|QUERYLENS_DATABASE_URL|SQLAlchemy application database URL. Use an empty dedicated PostgreSQL database after migration or the automatic local SQLite default.|
|QL_SOURCES|JSON map of logical names to absolute SQLite paths or read-only PostgreSQL URLs. Both roles can inspect configured schemas. Use alphanumeric names, underscores and hyphens. Reserve demo.|
|QL_MODELS|Trusted model directory, default results/ml.|
|QL_DOCS|Trusted documentation directory, default docs.|
|QL_VECTORS|Optional faiss after installing the vectors extra. Default sparse cosine uses the standard library.|
|QL_OLLAMA_MODEL|Optional already installed local model. Only the fixed loopback provider receives excerpts. Unset for extractive answers.|

For a custom SQLite study, set `QL_SOURCES` to a JSON object such as `{"library":"C:/data/books.db"}` before starting. Select library in the console, paste operations from [library.json](examples/library.json) into **Save a custom workload**, select the saved workload and leave profile on mixed. Its frequencies define the actual mix. The browser has no path or credential entry field. URLs are for inspection, use a plain local path for benchmark jobs. PostgreSQL setup and schema are in [DATABASE.md](docs/DATABASE.md).

## API v1

The service publishes its machine-readable schema at [/openapi.json](http://127.0.0.1:8000/openapi.json). Prefix all routes below with `/api/v1`. JSON requests need a content length. Responses carry X-Request-ID. Errors return a detail field. Use Authorization with Bearer and the returned access_token. Tokens expire in one hour. A local PowerShell example follows.

```powershell
$api = "http://127.0.0.1:8000/api/v1"
$payload = @{username="admin"; password=$env:QL_ADMIN_PASSWORD} | ConvertTo-Json
$session = Invoke-RestMethod "$api/auth/token" -Method Post -ContentType application/json -Body $payload
$headers = @{Authorization="Bearer $($session.access_token)"}
Invoke-RestMethod "$api/connections/demo/schema" -Headers $headers
$job = Invoke-RestMethod "$api/jobs" -Method Post -ContentType application/json -Headers $headers -Body '{"repeats":7,"predictive":true}'
Invoke-RestMethod "$api/jobs/$($job.id)" -Headers $headers
```

|Method|Route|Function|
|---|---|---|
|GET|/health|Application DB and scheduler readiness, public|
|POST|/auth/token|Username and password, public|
|GET|/connections, /connections/{key}/schema|Configured aliases, catalog, keys, indexes and counts or estimates|
|POST|/plans|Admin. Send source, sql and positional params for read plans and a conditional SQLite rewrite check|
|GET, POST|/workloads|List owned workloads or save a named operations array as admin. Save returns duplicate groups.|
|GET, POST|/jobs|List by status or queue a SQLite study as admin. Returns 202 on submission.|
|GET|/jobs/{key}|Persistent status, attempts, settings and failure category|
|POST|/jobs/{key}/cancel or /retry|Admin. Cancel queued/running work or retry a stopped job, at most three starts.|
|GET|/experiments, /experiments/{key}|Completed jobs and full report JSON, including predictive checks when enabled|
|GET|/recommendations/{key}|Paired greedy decisions only|
|GET|/regressions?base=ID&current=ID|Like-for-like query comparisons. Incompatible inputs return 409.|
|GET|/trends?source_key=demo&window=3|Baseline vs prior 2–10 matching observations in the last 12 selected studies|
|GET|/ml|Recorded evaluation and examples|
|POST|/ml/predict, /ml/monitor|Feature object or array of features and actual_ns. Responses include contributions or aggregate error and drift.|
|POST|/assistant|Admin. Send question and optional source, query, job and baseline keys for cited evidence.|

Jobs, experiments and workloads support limit 1–100 and offset from zero. The console uses the latest 100 jobs. Retry with the same source key resolves the current file. Pin immutable input files for repeatability. The scheduler polls a durable queue, serializes transitions under a mutex and starts one interpreter with a restricted environment. It marks abandoned running jobs interrupted on restart. Work submitted during outages should be checked by ID before resubmission. The queue admits four active or waiting jobs. Archive state and rotate to a fresh application database before 200 records. There is no automatic deletion. The 8 MiB JSON cap applies to each service report.

## Container preview

Generate independent random hex values for QL_DB_ROOT, QL_DB_APP, QL_JWT_SECRET and QL_ADMIN_PASSWORD outside version control. Use 32 random bytes per secret, encoded as hex. Keep environment files private. Never paste interpolated Compose output into logs.

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose down
```

Open [the loopback proxy](http://127.0.0.1:8080). PostgreSQL and the API use the internal network. The one-shot migration runs as the initializer, the API uses the table role, and state survives ordinary shutdown. Role creation runs only on an empty database volume. Changing an environment variable does not rotate an existing DB role. On Windows keep deployment/init.sh in LF format. Local startup and API restart passed. Run `python scripts/audit_compose.py` to repeat with disposable credentials and a fresh project on a free port 8080. It builds the API once and reuses the same image for migrations.

For AWS evaluation, use an isolated VPC, encrypted EBS, restricted EC2 instance role with access only to named secrets and an encrypted S3 prefix for reviewed, redacted artifacts. Deny public S3 access, require TLS, turn on lifecycle expiry and test restoration. Use an authenticated TLS ingress, private DB subnets and restricted security groups. Keep credentials outside images. No cloud resources were provisioned.

## Troubleshooting

- A missing administrator on first boot requires the bootstrap variable. Use a fresh private home to test separate accounts. Do not delete existing state.
- A failed job can indicate invalid bindings, nondeterminism, incompatible schema or an unavailable source. Reproduce on a trusted copy through the CLI for detailed errors.
- A 429 response means the rate or queue limit was reached. Pause polling or wait for current work to finish.
- A 503 model response means the registry is missing or unreadable. Restore the reviewed evaluation and active model together.
- If Docker reports a missing Linux engine pipe, start an authorized Docker engine before attempting the container checks.
- Optional vector wheels require compatible native runtimes. Unset QL_VECTORS to use sparse retrieval.

## Optional CPU evidence selector

Install the platform and local-model extras with a CPU-compatible llama-cpp-python build. To opt in, set `QL_SMOLLM_GGUF` to a trusted local SmolLM2 135M Q4_K_M file matching SHA-256 `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d`. No model is bundled or downloaded. A lock serializes calls to the cached CPU model. The grammar permits only a digit indexing a retrieved excerpt. If neither this setting nor `QL_OLLAMA_MODEL` is set, retrieval works without inference. Leave both unset for normal operation.

Jobs transition from queued to running and then completed, failed, cancelled or timed_out. A queued job can also be cancelled. Retry accepts legacy timeout records. A killed child can record memory_limit or interrupted. Startup marks abandoned running records failed. The Compose smoke script creates a random isolated project on loopback port 8080 and removes that project’s containers, volumes and network on shutdown.
