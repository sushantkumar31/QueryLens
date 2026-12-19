[Open the interactive demo](https://sushantkumar31.github.io/QueryLens/) to explore five measured SQLite studies, compare execution plans and recalculate the best measured configuration under custom limits. The two verified studies support regression comparison.

For new studies install the attached wheel with Python 3.11+ and SQLite 3.35+.

```shell
python -m pip install querylens-2.0.0-py3-none-any.whl
querylens serve
```

Open http://127.0.0.1:8765 and select **New benchmark**. Studies are saved under reports/dashboard. Use Ctrl+C to stop the local server after a run. The original CLI commands remain available.

The public demo is static. Local runs use generated data and predefined SQL only. Keep the server on loopback. Timing results exclude commit costs and vary by machine.
