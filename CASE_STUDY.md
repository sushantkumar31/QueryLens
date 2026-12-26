<!-- Generated from docs/CASE_STUDY.md. Maintain the canonical source in docs/. -->
# When faster reads are a poor recommendation

A composite index can reduce rows visited and still cost more than it saves. QueryLens compares both sides of that trade-off. It measures a workload as the sum of each operation's median elapsed time multiplied by the expected execution count. That sum models a serial cycle. It does not predict service throughput under contention.

## Evidence

1. On a disposable PostgreSQL 17.12 cluster, the 20,000-row uniform fixture with seed 13 showed a 76.4% median read improvement (95% paired interval 74.7–78.0%). A 32-row insert batch slowed by 40.8%. All eight write-heavy estimates were negative. On the two small skewed fixtures the read intervals included zero. The 64 KiB storage budget excluded every 20,000-row candidate. See [paired measurements](results/postgres/paired.json) and [methodology](docs/DATABASE.md).
2. A grouped SQLite comparison used 198 training observations, 20 validation observations and 20 held-out observations. Ridge MAE was 1.184 ms versus 1.388 ms for the median predictor. A decision tree had lower test MAE at 1.077 ms. Ridge R² was just 0.029. The released demonstration uses additive coefficients and a data-only loader. Results do not support generalizing to arbitrary workloads.
3. In the [training study](results/ml/evaluation.json), ranking four measured configurations including the baseline rather than all eleven saved seven timed evaluations. Planning still constructed all eleven configurations. Both the ML and exhaustive choices failed verification. In a [fresh search replay](results/strategies.json), the ML choice passed and exhaustive remained inconclusive. The repeat used the same model and seed. Search order, cache state and laptop background load can all affect these results. Do not select a winner from the fastest run.
4. In the [separate CLI example](results/predictive/results.json), greedy and predictive approaches accepted different sets. The model predicted about 90 ms for a baseline measured at 9.3 ms. That error illustrates why configuration ranking must lead to real trials.

## Decision

Retain greedy as the default. Offer the predictive shortlist as a separate, explicitly requested comparison. Require storage and write limits in search and fresh paired trials. Leave the source unchanged even when the check passes. An operator must review DDL and maintenance risks independently.

## Evidence-backed resume bullets

Use only statements that reflect your contribution. [Reproduction evidence](docs/FINAL_AUDIT.md) covers the measurements below.

- Built a Python and FastAPI database performance console with SQLite and PostgreSQL integration, validated by 97 passing tests and 91% statement coverage.
- Benchmarked 213 SQLite index configurations across four seeded studies with storage budgets, write limits and paired verification.
- Measured 768 PostgreSQL statements across eight synthetic scenarios, identifying a 72.6% read improvement with a 47.7% insert slowdown in one 20,000-row case.
- Evaluated six regression models on 238 grouped SQLite observations and tested predictive shortlisting with four timed configurations versus eleven in exhaustive search.

## STAR example from the local CLI smoke study

**Situation.** A 1,000-order workload offered six possible indexes. The storage budget was 20,000 bytes and write overhead was capped at 100%.

**Task.** Determine whether any recommendation justified its maintenance cost for each workload profile.

**Action.** Enumerate all 64 configurations with seven samples per operation. Verify the greedy proposals using four alternating pairs on fresh copies. Compare the source digest before and after. Run the predictive shortlist separately.

**Result.** The read-heavy profile accepted the customer index at 16,384 bytes. Median paired improvement was 53.62%. The mixed profile kept the baseline despite a 40.36% median gain because one pair reached 111.77% write overhead. The write-heavy search found no candidate. These are local smoke measurements under variable host load. [Raw samples](results/local-check/results.json) preserve the individual timings.
