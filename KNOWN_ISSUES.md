<!-- Generated from docs/KNOWN_ISSUES.md. Maintain the canonical source in docs/. -->
# Validation limits

- **Deployment**. Docker image, migration, proxy and restart smoke checks passed locally. Hosted CI and static Pages deployment passed on a92cdbc. No production traffic, host reboot, backup restore or failover test has been verified. The API uses a single scheduler and loopback HTTP.
- **PostgreSQL**. Live schema, plans, read-only adapter, migrations and PostgreSQL-backed API state were tested. PostgreSQL performance evidence uses disposable temporary tables. General PostgreSQL optimization and durable or concurrent PG workload benchmarking remain open.
- **Concurrency**. Use one service process. The lock, rate limiter and scheduler are process-local. Memory sampling is best effort. The server assumes trusted inputs and an operator-managed storage quota. The service caps report size and job count. It has no UI to archive data. Cache invalidation across service instances, failover and load testing remain open.
- **SQL**. Only a final redundant AND 1=1 on a narrow SQLite SELECT can be removed. Equivalence covers one snapshot and bindings. Join ordering estimates cardinality for connected inner joins. The index extractor can skip unsupported expressions and query shapes. It is not a complete optimizer.
- **Prediction**. Synthetic transfer accuracy is weak. ML shortlisting uses approximate selectivity and can miss interactions and useful configurations. Live ranking is limited to 64 MiB. The comparison still runs greedy. No guarantee of lower overall runtime. No production telemetry was evaluated.
- **Retrieval**. The local 135M model selected the expected citation for just one of five supported questions. The evaluation used a llama.cpp adapter. Native Ollama operation, learned semantic embeddings, free-form SQL generation and general answer correctness remain unverified. The model only selects supplied evidence. FAISS uses the same sparse features. The optional Windows vector test runs in a separate process to avoid native loader conflicts.
- **Quality**. Local coverage is statement coverage. Static typing uses mypy with imports skipped, without strict coverage of unannotated functions. The clean environment issued a Starlette test-client deprecation warning. The shared development environment advisory and remaining trust assumptions are recorded in SECURITY_REVIEW.md.
- **Demo**. New screenshots and a repeatable browser script cover the console. The existing video covers the older dashboard. FFmpeg was unavailable for a new recording.

## Local recheck limits

**Resolved on 26 December 2026.** The earlier Windows memory failure left no containers, volumes or networks for qlcheck3181bb3bb8. The serial Compose retest passed health, authentication, schema, benchmark, permissions and report persistence across an API restart. Teardown of qlcheck74a174a62d left zero project containers, volumes or networks. See the [release audit](FINAL_AUDIT.md).

The local llama.cpp 0.3.38 build raised an unsupported CPU instruction error. A compatible 0.3.2 build completed inference, with only one correct selection among five supported questions.
