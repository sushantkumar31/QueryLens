<!-- Generated from docs/PROJECT_SPEC.md. Maintain the canonical source in docs/. -->
# QUERYLENS — MASTER PROJECT SPECIFICATION

## 1. Role and objective

Act as an autonomous team of senior software engineers, database engineers, machine learning engineers, C++ developers, system architects, security engineers, DevOps engineers, UI/UX designers and QA engineers.

Upgrade QueryLens into a comprehensive:

**Intelligent Database Performance Engineering and Query Optimization Platform**

The platform must analyze database workloads, identify performance bottlenecks, predict query performance, recommend optimizations, detect regressions and experimentally verify recommendations.

Build a distinctive engineering product, not a tutorial project, basic CRUD application or superficial AI wrapper.

This specification supersedes all previous project requirements wherever they conflict.

## 2. Existing project handling

This prompt may be executed in an existing or new Codex session.

Before making changes:

- Inspect the current working directory.
- Identify the existing QueryLens repository.
- Inspect Git status, branches, recent commits and repository configuration.
- Read AGENTS.md, README, architecture documentation, progress records and experiment reports.
- Inspect the actual source code, tests, dependencies and dashboard.
- Run the existing test suite.
- Establish reproducible performance baselines.
- Identify incomplete, incorrect, redundant and poorly implemented functionality.
- Preserve working features and historical experimental results.
- Do not assume that previously reported achievements are correct.
- Do not unnecessarily rebuild the project.
- Do not overwrite unrelated user changes.
- Do not fabricate historical commits.

Treat every requirement in this specification as a target capability, regardless of previous completion status.

Create a requirement-to-implementation matrix containing:

- Requirement
- Existing implementation
- Missing functionality
- Implementation location
- Verification method
- Current status
- Supporting evidence

## 3. Execution mode

Focus exclusively on implementation.

Do not teach concepts, conduct quizzes, provide learning exercises or ask the user to implement code manually.

Use available development tools, terminal commands, filesystem access and repository tools.

Automatically:

1. Inspect.
2. Plan.
3. Implement.
4. Execute.
5. Test.
6. Debug.
7. Fix.
8. Retest.
9. Benchmark.
10. Document.
11. Continue to the next milestone.

Do not stop after routine successful steps.

Request approval only for actions requiring explicit permission, including destructive operations, system-level installations, paid services, credential access, remote publishing, licensing changes and stable release tagging.

Respect existing repository visibility and access permissions.

## 4. Product requirements

The final platform should support:

- SQLite and PostgreSQL.
- Database schema inspection.
- SQL workload management.
- SQL parsing and fingerprinting.
- Execution plan analysis.
- Query performance benchmarking.
- Index recommendation.
- Query rewriting.
- Performance regression detection.
- Workload clustering.
- Predictive query cost estimation.
- Explainable machine learning.
- Constrained optimization.
- Asynchronous benchmark execution.
- Grounded AI-assisted database investigation.
- Interactive dashboards.
- Reproducible experiments.
- Secure application APIs.
- Model lifecycle management.

## 5. Technology stack

Use compatible, maintained versions of:

### Core

- Python 3.11 or newer
- Modern C++17/20 where justified
- SQLite
- PostgreSQL
- SQLGlot
- NumPy
- Pandas

### Backend

- FastAPI
- Pydantic
- SQLAlchemy
- Alembic
- Async Python
- Redis where justified

### Machine learning

- Scikit-learn
- XGBoost or LightGBM where appropriate
- SHAP
- Matplotlib
- Seaborn
- MLflow

### Generative AI

- Lightweight local models or configurable model providers
- Hugging Face tooling where appropriate
- Embeddings
- FAISS or pgvector
- Optional LangChain or LlamaIndex
- Structured model outputs
- Restricted diagnostic tools

### Frontend

- HTML
- CSS
- JavaScript
- Lightweight charting and graph visualization

### Engineering

- Pytest
- Ruff
- Coverage
- Git
- GitHub Actions
- Docker
- Docker Compose
- Nginx
- Optional pybind11

Avoid unnecessary frameworks and infrastructure.

The core platform must work without paid APIs, GPU hardware or cloud services.

## 6. Architecture

Design a modular architecture with clear separation between:

- API layer
- Authentication and authorization
- Database adapters
- Schema inspection
- SQL parsing
- Workload management
- Execution plan analysis
- Benchmark engine
- Optimization engine
- Machine learning
- Generative AI
- Background workers
- Experiment tracking
- Application persistence
- Reporting
- Dashboard

Use clean interfaces, dependency injection, type hints, appropriate design patterns and SOLID principles.

Prefer composition over unnecessary inheritance.

Document important architecture decisions and trade-offs.

## 7. Database engineering

Implement modular SQLite and PostgreSQL adapters.

Support:

- Connection management
- Schema discovery
- Primary and foreign keys
- Constraints
- Existing indexes
- Table statistics
- Query execution plans
- Transactions
- ACID behavior
- Connection pooling where appropriate
- Database-specific capabilities

Use PostgreSQL for the full application configuration and retain a lightweight local mode where practical.

Implement SQLAlchemy models and Alembic migrations.

Design normalized application schemas with appropriate constraints and indexes.

Verify transaction behavior, rollback and concurrent access.

Never modify source databases automatically.

## 8. SQL analysis

Implement SQL parsing using a proper abstract syntax tree.

Support representative workloads containing:

- SELECT
- INSERT
- UPDATE
- DELETE
- Filtering
- Sorting
- Aggregations
- GROUP BY
- HAVING
- Joins
- Subqueries
- CTEs
- Window functions
- Views
- Transactions

Implement:

- Query normalization
- Query fingerprinting
- Table and column extraction
- Predicate analysis
- Join dependency analysis
- Index eligibility analysis
- Query complexity features
- Duplicate workload detection

Handle quoted identifiers, aliases, nested queries, NULL values, composite indexes and database-specific syntax.

Avoid relying on fragile regular expressions for SQL semantics.

## 9. Benchmark engine

Build a reliable experimental benchmarking system.

Support:

- Configurable warm-up runs
- Repeated measurements
- Seeded workload generation
- Read-heavy workloads
- Write-heavy workloads
- Mixed workloads
- Uniform and skewed data distributions
- Multiple database sizes
- Parameter variation
- Concurrent workloads
- Separate statement and durable transaction measurements
- Resource monitoring

Measure:

- Minimum and maximum latency
- Mean
- Median
- Standard deviation
- P95 and P99 where sample sizes justify them
- Throughput
- CPU utilization
- Peak memory
- Index storage
- Write overhead
- Benchmark execution time

Implement controlled snapshots or isolated benchmark databases.

Verify actual query results and write effects.

Ensure benchmark execution does not modify source data.

Use randomized or balanced experiment ordering to reduce systematic bias.

Preserve raw measurements and experiment metadata.

## 10. Index recommendation engine

Implement workload-aware index recommendations.

Support:

- Single-column indexes
- Composite indexes
- Existing index awareness
- Equality and range predicates
- Join predicates
- Sorting requirements
- Redundant index detection
- Storage budgets
- Write-performance constraints

Implement and compare:

- Simple heuristic baseline
- Highest-frequency query baseline
- Greedy selection
- Exhaustive search for bounded candidate sets
- Budget-constrained dynamic programming experiments where appropriate

Implement Pareto frontier analysis across:

- Read latency
- Write overhead
- Storage consumption
- Recommendation execution time

Do not assume independent index benefits when interactions exist.

Verify final recommendations using actual measurements.

Reject recommendations that fail verification or violate constraints.

## 11. Query optimization

Implement conservative SQL optimization rules.

Investigate:

- Redundant operations
- Unnecessary sorting
- Inefficient filtering
- Non-index-friendly predicates
- Avoidable repeated computation
- Join ordering
- Subquery transformations

Implement bounded join-order optimization experiments using dynamic programming where appropriate.

Validate semantic equivalence before presenting rewritten queries as safe alternatives.

Account for:

- NULL semantics
- Duplicate rows
- Ordering requirements
- Nondeterministic expressions
- Transaction effects
- Database-specific behavior

Never automatically execute generated modifications against a source database.

## 12. DSA and algorithm engineering

Apply relevant data structures and algorithms through genuine product functionality.

Use:

- Arrays and vectors for measurements
- Hash maps for query fingerprints
- Sets for candidate deduplication
- Trees for SQL syntax and execution plans
- Graphs for join dependencies
- BFS and DFS for plan traversal
- Heaps for candidate prioritization
- Greedy algorithms for index selection
- Backtracking for bounded configuration search
- Dynamic programming for appropriate optimization problems
- Sliding windows for regression monitoring
- Prefix sums for aggregated statistics
- Queues for background jobs
- Tries for autocomplete where justified
- Binary search for monotonic threshold problems
- Sorting and searching throughout the platform

Document time and space complexity of important algorithms.

Do not force unrelated DSA concepts into the project.

## 13. C++ optimization

Profile the Python implementation before introducing C++.

Identify computationally expensive operations such as:

- Candidate enumeration
- Workload aggregation
- Feature computation
- Optimization search

Where measurable benefits justify native implementation, create optional C++17/20 modules using pybind11.

Demonstrate:

- STL containers
- RAII
- Smart pointers
- Templates
- Lambda functions
- Exception-safe resource management
- Bounded multithreading

Maintain a Python fallback.

Test Python and C++ output equivalence.

Benchmark runtime, memory usage and integration overhead.

Do not retain unnecessary native complexity if it provides no meaningful advantage.

## 14. Machine learning

Build an actual query performance prediction pipeline using measured database experiments.

Extract features from:

- Query structure
- Execution plans
- Table sizes
- Index configuration
- Predicate selectivity
- Join structure
- Workload characteristics
- Database statistics

Implement:

- Data cleaning
- Missing-value handling
- Exploratory data analysis
- Categorical encoding
- Feature engineering
- Feature selection
- Scaling where appropriate
- Reproducible preprocessing pipelines

Evaluate:

- Simple statistical baseline
- Linear regression
- Regularized regression
- Decision trees
- Random Forest
- Gradient boosting
- XGBoost or LightGBM where justified

Use K-means for workload clustering.

Evaluate PCA for feature analysis where useful.

Prevent leakage between related query templates, datasets, snapshots and index configurations.

Use suitable grouped or time-aware splits.

Perform hyperparameter tuning on validation data only.

Measure:

- MAE
- RMSE
- R²
- Prediction error distribution
- Inference latency
- Training time
- Memory usage

Use SHAP or appropriate model-specific explanations.

## 15. Signature technical contribution

Develop an ML-assisted workload optimization engine.

Use predictive cost models to prioritize candidate index configurations before actual benchmarking.

Compare against:

- Traditional heuristic selection
- Greedy measured selection
- Exhaustive bounded search
- ML-assisted candidate prioritization

Measure:

- Recommendation quality
- Number of benchmark evaluations
- Search time
- Final measured latency
- Storage usage
- Write overhead
- Prediction error

The ML model must assist optimization, not replace experimental verification.

Document when predictive optimization succeeds and when it fails.

Do not claim global novelty or optimality without evidence.

## 16. Generative AI SQL assistant

Build an optional grounded database engineering assistant.

Allow users to ask questions about:

- Database schemas
- Query execution plans
- Performance bottlenecks
- Index recommendations
- Benchmark results
- Query rewriting suggestions
- Historical regressions

Implement retrieval over:

- Schema metadata
- Database documentation
- Execution plans
- Recorded experiments
- Project documentation

Implement:

- Document parsing
- Chunking
- Tokenization
- Embeddings
- Semantic similarity
- Vector search
- Keyword search
- Hybrid retrieval
- Reranking
- Source citations
- Structured outputs
- Evidence-based abstention

Provide restricted diagnostic tools for:

- Schema inspection
- Query plan retrieval
- Experiment retrieval
- Recommendation inspection
- Approved benchmark requests

Optionally expose read-only diagnostic tools through MCP.

Treat retrieved content as untrusted data.

Prevent prompt injection from overriding tool permissions.

Never allow an LLM to execute unrestricted SQL or database modifications.

Evaluate retrieval recall, answer grounding, SQL correctness, unsupported claims, latency and resource consumption.

Use a configurable local or external model provider.

Keep the entire core platform functional when no model is available.

## 17. Backend API

Implement FastAPI endpoints for:

- Authentication
- Database connections
- Schema inspection
- Workloads
- Execution plans
- Benchmark jobs
- Optimization recommendations
- Regression reports
- ML predictions
- Model explanations
- Experiments
- AI assistant
- Application health

Implement:

- Pydantic validation
- Dependency injection
- Appropriate HTTP methods and status codes
- Pagination
- Filtering
- Structured errors
- API versioning
- Request identifiers
- OpenAPI documentation
- Asynchronous operations where appropriate

Use bounded background workers for expensive jobs.

Implement job persistence, cancellation, timeouts, retries and concurrency limits.

Avoid blocking the asynchronous event loop with CPU-intensive operations.

## 18. Security

Implement:

- Secure password hashing
- JWT authentication
- Role-based authorization
- Credential protection
- Secrets management
- Request validation
- Rate limiting
- Resource limits
- Safe SQL handling
- Audit logging
- Restricted database permissions
- Explicit approval for schema modifications

Prevent unauthorized access to database credentials and benchmark results.

Do not expose sensitive connection strings in logs or reports.

Use least-privilege database connections.

Protect against unsafe SQL, oversized requests, unbounded query execution and malicious retrieved documents.

Do not claim complete SQL sandboxing or production security without validation.

## 19. Core computer science and system design

Demonstrate practical application of:

- Processes and threads
- Synchronization
- Mutexes and semaphores where appropriate
- Race condition prevention
- Deadlock handling
- Memory management
- File systems
- TCP/IP
- HTTP and HTTPS
- Client-server architecture
- Connection pooling
- Caching
- Backpressure
- Concurrency limits
- Latency and throughput trade-offs

Use Redis for justified caching or coordination.

Implement cache invalidation and expiration policies.

Document horizontal and vertical scaling, load balancing, replication, sharding and consistency trade-offs.

Implement bounded local scaling experiments where useful.

Do not claim distributed production deployment based only on design documentation.

## 20. Dashboard

Build a professional database engineering interface.

Include:

### Overview

- Database status
- Workload summary
- Active jobs
- Performance trends
- Recent regressions

### Database explorer

- Tables
- Columns
- Relationships
- Constraints
- Existing indexes

### Query explorer

- SQL editor
- Query fingerprints
- Execution plan visualization
- Query complexity information

### Benchmark laboratory

- Workload configuration
- Live job progress
- Benchmark comparisons
- Raw measurement export

### Optimization center

- Recommended indexes
- Query rewrite suggestions
- Measured improvements
- Storage and write trade-offs
- Pareto frontier visualization

### Machine learning laboratory

- Model comparisons
- Predicted versus actual latency
- Feature importance
- SHAP explanations
- Model performance monitoring

### AI assistant

- Grounded answers
- Evidence citations
- Restricted diagnostic tools
- Clear unavailable-model states

### Experiment explorer

- Reproducible configurations
- Historical results
- Baseline comparisons
- Negative results

Use actual application data.

Avoid decorative charts, fabricated metrics and nonfunctional controls.

Implement responsive layouts, keyboard accessibility, loading states, empty states and error states.

Verify functionality using browser automation where available.

## 21. DevOps

Implement:

- Reproducible dependency management
- Dockerfiles
- Docker Compose
- Persistent volumes
- Container networking
- Environment configuration
- Health checks
- Graceful shutdown
- Nginx reverse proxy configuration
- Secure deployment configuration
- GitHub Actions CI/CD

Run tests across appropriate supported Python versions and operating systems.

Build and validate application packages.

Provide local deployment commands.

Provide optional AWS deployment documentation covering IAM, EC2 and S3.

Do not provision paid infrastructure without approval.

Kubernetes and Terraform are optional infrastructure experiments, not mandatory dependencies.

## 22. MLOps

Implement:

- Reproducible training pipelines
- Dataset version tracking
- MLflow experiment tracking
- Model versioning
- Model serialization
- Model registry or equivalent lifecycle management
- FastAPI model serving
- Input schema validation
- Model performance monitoring
- Data drift detection
- Model drift evaluation
- Controlled model promotion
- Model rollback

Load only trusted serialized artifacts.

Do not automatically promote models without validation.

## 23. Testing and quality assurance

Implement meaningful:

- Unit tests
- Integration tests
- API tests
- Database tests
- Migration tests
- Algorithm correctness tests
- ML pipeline tests
- Data leakage checks
- Security tests
- Concurrency tests
- Resource-limit tests
- Dashboard tests
- End-to-end tests
- Regression tests

Test failure conditions, malformed input, database disconnection, worker cancellation and interrupted experiments.

Target at least 85% meaningful core-module coverage.

Do not write superficial tests merely to increase coverage.

Run formatting, linting, type checks where appropriate and dependency security checks.

## 24. Experimental validation

Run reproducible experiments across:

- Multiple datasets
- Multiple database sizes
- Multiple random seeds
- Multiple workload profiles
- Multiple index budgets
- Multiple concurrency levels
- SQLite and PostgreSQL

Preserve:

- Raw measurements
- Experiment configurations
- Hardware information
- Software versions
- Random seeds
- Dataset provenance
- Baseline results
- Failed experiments
- Negative results

Use appropriate statistical comparisons and uncertainty estimates.

Distinguish synthetic results from real-world validation.

Never fabricate benchmark improvements.

## 25. Resource constraints

Design for CPU-only development on an ordinary laptop.

Keep the default configuration lightweight.

Make heavy components optional.

Use bounded datasets, worker counts, model sizes, storage retention and execution time.

Inspect actual available memory and disk space before downloading large dependencies or models.

Avoid unnecessary paid APIs, GPU requirements and cloud resources.

## 26. Repository structure

Organize the repository appropriately, using a structure similar to:

- src/querylens/
- native/
- tests/
- dashboard/
- experiments/
- results/
- datasets/
- scripts/
- configs/
- migrations/
- deployment/
- docs/
- .github/workflows/
- AGENTS.md
- README.md
- pyproject.toml
- .gitignore

Adapt the existing structure instead of creating redundant directories.

Exclude secrets, virtual environments, caches, large generated databases and unnecessary model artifacts.

## 27. Persistent project management

Maintain:

- AGENTS.md
- docs/PROJECT_SPEC.md
- docs/PROGRESS.md
- docs/DECISIONS.md
- docs/EXPERIMENTS.md
- docs/KNOWN_ISSUES.md
- docs/REQUIREMENTS_MATRIX.md

Track requirements using:

- Planned
- In progress
- Implemented
- Tested
- Verified
- Blocked
- Not applicable, with justification

Read these records at the beginning of every new session.

Update them after each milestone.

Never mark functionality verified without actual evidence.

## 28. Implementation milestones

Execute sequentially:

### Phase 0 — Repository audit

Inspect the environment, existing code, tests, architecture and baseline performance.

### Phase 1 — Foundation

Improve modular architecture, dependency management and application configuration.

### Phase 2 — Database engineering

Implement SQLite and PostgreSQL adapters, schemas, migrations and transaction validation.

### Phase 3 — SQL and benchmarking

Complete SQL analysis, execution plans, workload generation and benchmark correctness.

### Phase 4 — Optimization algorithms

Complete index recommendations, constrained search, Pareto analysis and safe query rewriting.

### Phase 5 — Backend and security

Complete FastAPI, authentication, authorization, persistence and bounded workers.

### Phase 6 — Machine learning

Build measured datasets, prediction pipelines, workload clustering and explainability.

### Phase 7 — Predictive optimization

Integrate ML-assisted candidate prioritization and compare against measured baselines.

### Phase 8 — Native optimization

Profile and implement optional justified C++ acceleration.

### Phase 9 — Generative AI

Implement grounded SQL assistance, retrieval evaluation and restricted diagnostic tools.

### Phase 10 — Dashboard

Complete the functional interactive engineering interface.

### Phase 11 — DevOps and MLOps

Complete containers, CI, deployment configuration and model lifecycle management.

### Phase 12 — Final validation

Execute full tests, benchmarks, security checks and browser verification.

### Phase 13 — Release preparation

Complete documentation, demonstrations, technical case study and verified resume bullets.

Continue automatically through ordinary milestones.

## 29. Documentation

Produce a professional README containing:

- Problem statement
- Product overview
- Technical differentiation
- Architecture diagram
- Technology stack
- Installation
- Quick start
- Usage examples
- API documentation
- Actual dashboard screenshots
- Algorithm descriptions
- Experimental methodology
- Verified benchmark results
- Security model
- Resource requirements
- Known limitations
- Reproduction instructions

Also provide:

- UML diagrams where useful
- Database ER diagram
- Architecture decision records
- Technical case study
- Deployment guide
- Troubleshooting guide
- Release notes

## 30. Final acceptance criteria

The project is complete only when:

- A clean installation works.
- Core functionality operates without an LLM.
- Database adapters are verified.
- Benchmark correctness is demonstrated.
- Recommendations are experimentally validated.
- ML comparisons are reproducible.
- Security controls are tested.
- Dashboard controls function correctly.
- Core tests pass.
- CI results are accurately reported.
- Documentation matches implementation.
- Known limitations are explicit.
- Resume claims are supported by evidence.

If a requirement cannot be implemented or validated, document the exact blocker instead of pretending completion.

## 31. Final deliverables

Produce:

1. Complete source code.
2. Functional dashboard.
3. Reproducible installation and startup commands.
4. Architecture documentation.
5. API documentation.
6. Actual test and coverage reports.
7. Reproducible benchmark results.
8. ML evaluation reports.
9. Security audit.
10. Performance profiling report.
11. Deployment configuration.
12. Recorded demonstration where practical.
13. Technical case study.
14. Final requirement coverage matrix.
15. Known limitations.
16. Three or four evidence-backed ATS-friendly resume bullets.
17. Release-ready package.

Do not publish, change licensing or create stable release tags without required approval.

## 32. Continuation protocol

When execution limits are reached:

- Save all changes.
- Record verified milestones.
- Record failing tests and blockers.
- Record the exact next implementation step.
- Preserve reproducible commands.

When the user says Continue, resume from the recorded state without repeating completed work unnecessarily.

When the user says Finalize, perform a comprehensive independent audit before preparing release deliverables.

## 33. Start immediately

Begin with read-only repository and environment inspection.

Create the requirements matrix.

Establish baseline tests and measurements.

Then begin implementation.

Do not stop after providing a plan.

Build the actual product.