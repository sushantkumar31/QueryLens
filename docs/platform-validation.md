# Initial preview verification report

This historical record predates the [final audit](FINAL_AUDIT.md), which includes a live PostgreSQL suite, Docker and CPU inference.

Windows 11, Python 3.12.10, SQLite 3.49.1, SQLGlot 30.41.0. After this local validation, [GitHub Actions run 51301259003](https://github.com/sushantkumar31/QueryLens/actions/runs/51301259003) passed on main for Python 3.11 through 3.13 on Windows and Ubuntu.

|Check|Recorded local outcome|
|---|---|
|Starting point 9ef7317|60 passed, 93% statement coverage|
|python -m pytest -q|96 passed, 1 skipped in 35.10 s|
|python -m coverage run --source=querylens -m pytest -q|96 passed, 1 skipped in 53.22 s|
|python -m coverage report --fail-under=85|[90% total](../results/coverage.txt), 219 missed of 2,301 statements. Offline CLI module subset 94%.|
|Live PostgreSQL test source|11 data tests passed in 6.93 s on PostgreSQL 17.12, including the default suite's skipped integration case|
|PostgreSQL service smoke|Separate app and source databases. Read-only inventory plan returned Index Scan. A SQLite study with 3 repeats and 1 warm-up completed and its verification was retrieved from PostgreSQL.|
|python scripts/site.py|Successful build of the nine original studies|
|Ruff and node --check|Passed Python lint and console JavaScript syntax|
|python -m mypy --ignore-missing-imports --follow-imports=skip src/querylens|24 modules passed the scoped type check|
|Fresh platform install|pip check passed. Wheel included HTML, CSS and JS for console and legacy viewer. Three service tests passed against the installed wheel.|
|Edge through playwright-core 1.66.1|Login, schema, plan, generated and custom studies, ML verification, export, prediction, monitoring and evidence passed. All eight views checked for horizontal overflow at 375 px.|
|Dependency review|Pinned platform/test resolution had no reported advisory. See [audit scope](SECURITY_REVIEW.md).|
|docker compose config --quiet|Valid. Docker Linux pipe missing. No running container validation.|

## Repeat locally

Use a separate Python 3.12 environment. Enable the live integration case by setting QUERYLENS_TEST_POSTGRES to an authorized disposable read-only source. Set OMP_NUM_THREADS and OPENBLAS_NUM_THREADS to 1 on constrained machines.

```sh
python -m pip install -c requirements-platform.txt -e ".[test,platform,ml,vectors]"
python -m pytest -q
python -m coverage run --source=querylens -m pytest -q
python -m coverage report --fail-under=85
python scripts/site.py
python -m pip wheel --no-deps . -w dist/preview
python -m pip check
node --check src/querylens/console/app.js
npm install --no-save --package-lock=false playwright-core@1.66.1
node scripts/console_smoke.cjs
```

The smoke test needs Edge or a supported Chromium channel set in QL_BROWSER. It starts a local server on port 18741, generates throwaway credentials, saves screenshots in docs and uses an isolated ignored reports directory. Its screenshots contain only synthetic data. Optional vector parity runs in an isolated interpreter after an in-process Windows DLL loader failure. The fixture provider test exercises invalid output without sending data to a model.

## Release notes for 3.0.0.dev0

The initial local wheel passed the clean installation and three API checks again in 12.63 s. SHA-256 for querylens-3.0.0.dev0-py3-none-any.whl is `c7c8a33badc68239f901d8f5a0e5389ec1892aef00f7c360ea44f8ecd709cac7`. The local source archive includes the recorded datasets and migrations. Neither artifact is published.

The offline commands and recorded study schema remain compatible. A new optional model-registry argument adds predictive results without changing the default algorithm. The authenticated application and static demo are separate. Migrations apply only to new application state. This local wheel is a development preview. Stable tagging, license changes and publication are outside this run.
