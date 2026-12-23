"""Train, audit or explicitly activate a local model."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from querylens.ml import activate, monitor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("reports/ml"))
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--promote")
    actions.add_argument("--rollback", action="store_true")
    actions.add_argument("--monitor", type=Path)
    parser.add_argument("--no-tracking", action="store_true")
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.promote or args.rollback:
        activate(args.root, args.promote)
    elif args.monitor:
        print(json.dumps(monitor(args.root, json.loads(args.monitor.read_text()))))
    else:
        from querylens.ml_training import train

        result = train(args.root, not args.no_tracking, args.replay)
        print("Candidate", result["version"])
        for row in result["models"]:
            print(row["name"], row["validation_mae_ns"], row["mae_ns"])


if __name__ == "__main__":
    main()
