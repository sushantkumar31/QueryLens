import argparse
import json
import sqlite3
from pathlib import Path

from .database import generate
from .reporting import load, regressions, render
from .study import study


def main():
    parser = argparse.ArgumentParser(prog="querylens")
    commands = parser.add_subparsers(dest="action", required=True)
    gen = commands.add_parser("generate")
    gen.add_argument("database", type=Path)
    gen.add_argument("--orders", type=int, default=10000)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--skew", action="store_true")
    run = commands.add_parser("run")
    run.add_argument("database", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--profile", choices=["mixed", "read", "write"], default="mixed")
    run.add_argument("--budget", type=int, default=1048576, help="additional bytes")
    run.add_argument(
        "--max-write",
        type=float,
        default=100,
        help="maximum weighted write overhead in percent",
    )
    run.add_argument("--repeats", type=int, default=21)
    run.add_argument("--warmup", type=int, default=3)
    run.add_argument("--exhaustive", action="store_true")
    run.add_argument(
        "--suite", action="store_true", help="all profiles and uncapped storage"
    )
    report = commands.add_parser("report")
    report.add_argument("output", type=Path)
    diff = commands.add_parser("compare")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("current", type=Path)
    diff.add_argument("--threshold", type=float, default=10)
    args = parser.parse_args()
    try:
        if args.action == "generate":
            generate(args.database, args.orders, args.seed, args.skew)
            print(args.database)
        elif args.action == "compare":
            changes = regressions(
                load(args.baseline), load(args.current), args.threshold
            )
            print(json.dumps(changes, indent=2))
            return int(any(c["flagged"] for c in changes))
        else:
            if args.action == "run":
                data = study(
                    args.database,
                    args.output,
                    args.profile,
                    args.budget,
                    args.max_write,
                    args.repeats,
                    args.warmup,
                    args.exhaustive,
                    args.suite,
                )
                for p, r in data["results"].items():
                    print(p, r["greedy"])
            render(args.output)
            print(args.output / "index.html")
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
