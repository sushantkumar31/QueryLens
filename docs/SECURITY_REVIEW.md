# Security review of the development preview

Designed for a trusted local operator. Do not expose the application to the public internet. The static demo contains only allowlisted historical studies.

## Boundaries and checks

- Argon2 password hashes, two simultaneous hash operations, audience-bound HS256 tokens with expiration and a fresh server-side role lookup. Credentials are supplied by the operator. The browser stores the token in memory. Logout clears the client session. A copied token remains usable until expiration or signing-key rotation.
- Login rate limit 10 per minute and general limit 240 per minute per peer in one process. No permissive cross-origin policy. Request bodies capped at 128 KiB and chunked requests refused. Headers include CSP, no-store, nosniff and a request ID. Reverse proxies may share a single rate bucket. No DDoS or multi-node guarantees.
- Both configured roles can see allowed schema metadata. Admin is trusted with SQL, plans, assistant and job actions. Owner checks guard reports and workloads. Audit events record authentication, submissions, actions and outcomes. Logs are not tamper resistant. Sensitive SQL, parameters and metadata remain in state and exports. Protect the entire home, registry, backups and temporary directory with OS permissions.
- Client-supplied connection strings are not accepted. SQLite opens read-only and benchmarks run against snapshots. PostgreSQL uses read-only transactions, lock and statement deadlines. Configure a restricted role with no dangerous function privileges. SQLGlot checks and SQLite authorizers reduce risk but do not sandbox hostile databases, virtual tables, user functions or arbitrary SQL. Use only reviewed sources and workloads. There is no endpoint to apply index DDL.
- The assistant returns verbatim evidence or abstains. An optional local provider selects one bounded integer. The model receives no credentials or service token and has no tool execution path. Benchmark submission remains an authenticated user action. Treat excerpts as untrusted. Do not enable a model for sensitive data without reviewing its local logging and network behavior.
- Tests cover unauthenticated access, invalid credentials and token, viewer restrictions, ownership isolation, malformed workloads, oversized requests, write rejection, offline sources, recovery, rate limits, queue pressure, timeout and cancel. Model tests simulate a hostile response. The Edge run tested UI paths, without a penetration test.

## Dependency audit

A fresh Python 3.12 platform and test install produced [requirements-platform.txt](../requirements-platform.txt). The public advisory check reported no known vulnerabilities for those pinned dependencies. Recheck with `python -m pip_audit --disable-pip --no-deps -r requirements-platform.txt`. This file records a Windows resolution. On other platforms use it as constraints and audit the resolved environment. Optional training, tracking, FAISS, base images and browser tooling are outside this result.

The pre-existing development environment audit flagged Pillow 13.0.0, CVE-2026-137940, with no listed fixed version in that response. The clean service does not install Pillow. No unrelated packages were removed. Avoid processing untrusted images in that environment. No external security certification or public deployment is claimed.

## Finalization checks

The service has no built-in login password. Bootstrap values come from the operator. Test users and CI PostgreSQL now use per-run random secrets. The CI database port binds only to loopback. The static viewer escapes quoted option values and operation identifiers. The prior release history scanned clean with Gitleaks 8.24.3 in redacted mode. Neither the private application state nor test database files are part of the release inputs.

The repeat audit reported no advisory for the exact package versions in either requirements list. The optional constraints do not cover every transitive dependency. SQL validation and query deadlines remain defense in depth for trusted operators. The service cannot guarantee protection against hostile extensions, native failures, decompression or memory spikes between RSS samples. The model receives excerpts only when enabled. No retrieved text grants permissions. See [audit](FINAL_AUDIT.md).
