# Independent reproduction

The files here are fresh measurements, separate from the original release series. All databases are seeded synthetic fixtures. Paths below target new ignored output directories. Use the project virtual environment from the repository root with the platform, ml and test extras. Use Python 3.12 and one OpenMP and BLAS thread. Leave prior studies untouched.

## Tests and database experiments

```sh
python -m pytest -q -rs
python -m coverage run --source=querylens -m pytest -q -rs
python -m coverage report
python scripts/validate.py reports/check-matrix
python -m querylens.cli generate reports/check-demo.db --orders 1000
python -m querylens.cli run reports/check-demo.db reports/check-suite --repeats 7 --budget 20000 --suite
python -m querylens.cli run reports/check-demo.db reports/check-predictive --repeats 3 --model-registry results/ml
python -c "import os; from scripts.concurrency import main; os.makedirs('reports/check-contention'); os.chdir('reports/check-contention'); main()"
python scripts/postgres_experiment.py --bin /path/to/postgresql/bin --output reports/check-pg.json
python -m scripts.pg_service_smoke /path/to/postgresql/bin
```

For the live suite, provide QUERYLENS_TEST_POSTGRES pointing to a disposable SELECT-only source. Without it the integration case skips. [Default coverage](coverage.txt) and [live coverage](live-coverage.txt) are separate. PostgreSQL 17.12 and SQLite measurements used the same Windows host. The matrix file names use order count and seed. Matrix repetitions use 31 measurements and six paired rounds. The 1,000-order demonstration uses fewer measurements and is only a functional example. Warm statements exclude commits. The six commit and statement files distinguish transaction timing from savepoint timing. Concurrent OS activity, including setup and other audit checks, can affect the laptop results.

## Models and assistant

```sh
python scripts/train.py --root reports/check-replay --no-tracking --replay results/ml/3d100868fd5c28488e1ae91029f2981ff66703f9ed5eb96799b82c5c0771059f.json
python scripts/train.py --root reports/check-refit --no-tracking
python scripts/evaluate_assistant.py
```

[Replay](replay/evaluation.json) trains on archived timings. [Refit](refit/evaluation.json) regenerates, remeasures and trains. Search times in both runs include new measurements. Neither run promotes a model. Refit and replay store candidate JSON by SHA-256. They share the training code but use different observed targets.

For the optional [CPU evaluation](assistant.json), use an isolated environment with llama-cpp-python 0.3.2, diskcache, Jinja2 and the existing platform and NumPy dependencies. Supply [SmolLM2-135M-Instruct-Q4_K_M.gguf](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF) outside version control. Its SHA-256 is checked by the script. Leave loopback port 11434 free and unset QL_VECTORS. Run `python -m scripts.audit_assistant /path/to/model.gguf`. The validation adapter implements just the selection request against real llama.cpp inference. It is not an Ollama installation. Two CPU threads, no GPU, a 2,048-token context and a JSON-choice grammar were used. An initial 0.3.38 wheel failed CPU initialization on this host.

## Interpretation

A positive read saving can coexist with negative weighted write-heavy results. Compare the [original PostgreSQL trials](../postgres/paired.json) with [new trials](postgres.json). In the SQLite matrix, seed 42 at 10,000 orders changed from accepted to inconclusive for mixed and read profiles. Reproduction means executing the same procedure on matching data, without requiring that noisy decisions agree.
