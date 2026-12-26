<!-- Generated from docs/DECISIONS.md. Maintain the canonical source in docs/. -->
# Architecture decisions

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as FastAPI
    participant D as Metadata database
    participant W as Scheduler
    participant P as Benchmark child
    B->>A: Submit authorized workload
    A->>D: Check ownership and queue capacity
    A->>D: Persist queued job and audit event
    A-->>B: 202 and job ID
    W->>D: Claim oldest queued job
    W->>P: Pass allowlisted path and parameters
    P->>P: Snapshot, measure and verify
    alt Finished within bounds
        P-->>W: Validated report
        W->>D: Commit report and completed status
    else Cancelled or over limit
        W->>P: Terminate process
        W->>D: Preserve terminal status
    end
    B->>A: Request owned experiment
    A->>D: Check owner and retrieve report
    A-->>B: Recorded evidence
```

## Separate source and state

Keep the SQLite CLI on SQLGlot and the standard library. Install the platform extra for FastAPI, SQLAlchemy, PostgreSQL and process monitoring. Training and optional vector search stay out of the serving path. Application migrations never target a source. Read-only source adapters use a short-lived transaction with NullPool. Persistent application state uses SQLAlchemy pools and unique constraints. See [schema and ER diagram](docs/DATABASE.md).

## One scheduler

Each process owns one durable queue consumer. A mutex guards transitions, a semaphore bounds password hashing and blocking endpoints run outside the event loop. One child at a time performs heavy work so cancellation and timeouts can terminate it. Four outstanding jobs bound backlog. The database is the authority for results, with a single transaction for completion and report insertion. After interruption the service marks abandoned jobs failed and permits explicit retry.

No distributed lock is provided. Vertical scaling primarily allows larger working sets. Before load balancing across processes, separate the scheduler, use transactional job leases and idempotent completion, enforce a shared rate limiter and split by tenant only when volume justifies the routing cost. Read replicas may serve stale reports, so keep job transitions and read-after-submit on the primary. Partitioning across tenants complicates global experiments and deduplication. Distributed operation is a design option only.

## Cache and algorithms

A Lab memoizes configuration measurements only within one frozen study. Verification bypasses the cache. SQL order metadata uses a bounded LRU keyed by SQL and result columns. HTTP responses prohibit storage. Live schemas are queried again on connection changes. No time-based shared cache or Redis is required.

- Greedy compares measured marginal savings per byte. Exhaustive checks at most 2⁸ configurations. Index interactions make an additive knapsack objective unreliable. A dynamic program is used for connected join subsets instead.
- Shortlisting scores up to 16 singletons and the first 16 lexicographic pairs. Selecting k out of c estimated configurations with a heap costs O(c log k). The full predicted-cost map takes O(c) space. Planning still builds indexes and can dominate runtime. Trial Pareto analysis is quadratic in the number of measured configurations. A separate four-dimensional frontier compares whole search methods.
- A rolling baseline retains w+1 cumulative costs per settings group for O(1) updates and O(w) space per group. Rolling alerts compare the latest unindexed weighted latency to the previous matching mean. The more detailed regression endpoint compares operation medians with bootstrap intervals.
- See [SQL algorithms](docs/ANALYSIS.md) for plan traversals and join DP. There is no monotonic performance guarantee as indexes are added. Binary search on workload benefit would be unsound. The editor has no need for a custom trie.
- Profiling implicated benchmark calls. No measured case justified a native extension. No C++ speed claim is made.

## Model boundaries

Use a preselected Ridge serving model for auditable additive explanations. Exact standardized linear contributions avoid a separate SHAP runtime. Scikit-learn gradient boosting supplies a nonlinear baseline. Browser charts and tabular JSON avoid a plotting stack on the laptop. The extractive assistant supports bounded vocabulary normalization and TF-IDF vector retrieval. FAISS is optional. The optional local model only selects an existing excerpt. An assistant answer cannot schedule a job, edit schema or execute model-generated SQL.

## Strategy and snapshot compatibility

Expose the requested CLI names while preserving historical report keys naive and single_query. Select one verification method explicitly and keep predictive verification reusable. The PostgreSQL snapshot interface shares read visibility through the server. Its capability flags distinguish shared visibility from an isolated writable benchmark clone. Keep the database source read-only in both paths.
