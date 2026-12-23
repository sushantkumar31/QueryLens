"""Record balanced SQLite contention trials with a common seed."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from querylens.database import generate
from querylens.experiments import run_experiment


def main():
    output = Path("results/concurrency")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "source.db"
        generate(path, 10000)
        for i, workers in enumerate((1, 2, 4)):
            for durable in (True, False) if i % 2 else (False, True):
                record = run_experiment(path, workers, 100, durable)
                name = "commit" if durable else "statement"
                (output / f"{name}-{workers}.json").write_text(
                    json.dumps(record, indent=2) + "\n", encoding="utf-8"
                )
                print(name, workers, round(record["throughput_ops_sec"]), "ops/s")


if __name__ == "__main__":
    main()
