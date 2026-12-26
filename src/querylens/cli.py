import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .database import generate
from .recommender import STRATEGIES
from .reporting import load, regressions, render
from .study import study


def main():
    parser = argparse.ArgumentParser(prog="querylens")
    parser.add_argument("--version", action="version", version="QueryLens 3.0.0.dev0")
    commands = parser.add_subparsers(dest="action", required=True)
    dashboard = commands.add_parser("serve", help="Start the local dashboard")
    dashboard.add_argument("--port", type=int, default=8765)
    dashboard.add_argument("--root", type=Path, default=Path("reports/dashboard"))
    gen = commands.add_parser("generate")
    gen.add_argument("database", type=Path)
    gen.add_argument("--orders", type=int, default=10000)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--skew", action="store_true")
    run = commands.add_parser("run")
    run.add_argument("database", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--profile", choices=["mixed", "read", "write"], default="mixed")
    run.add_argument(
        "--workload",
        type=Path,
        help="Custom JSON operations for a trusted SQLite database",
    )
    run.add_argument(
        "--verification-rounds",
        type=int,
        default=4,
        help="Even number of paired checks (4 to 20)",
    )
    run.add_argument(
        "--max-rows",
        type=int,
        default=100000,
        help="Maximum rows returned per statement",
    )
    run.add_argument(
        "--max-frequency",
        type=int,
        default=1000000,
        help="Maximum custom operation weight",
    )
    run.add_argument("--budget", type=int, default=1048576, help="additional bytes")
    run.add_argument(
        "--max-write",
        type=float,
        default=100,
        help="maximum weighted write overhead in percent",
    )
    run.add_argument("--repeats", type=int, default=21)
    run.add_argument("--warmup", type=int, default=3)
    run.add_argument("--strategy", choices=tuple(STRATEGIES), default="greedy", help="Strategy to verify on fresh copies")
    run.add_argument("--exhaustive", action="store_true")
    run.add_argument("--model-registry", type=Path, help="Also verify a predictive shortlist using a trusted local model directory")
    run.add_argument(
        "--suite", action="store_true", help="all profiles and uncapped storage"
    )
    report = commands.add_parser("report")
    report.add_argument("output", type=Path)
    diff = commands.add_parser("compare")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("current", type=Path)
    diff.add_argument("--threshold", type=float, default=10)
    diff.add_argument(
        "--strict",
        action="store_true",
        help="require identical trial sets and environment",
    )
    args = parser.parse_args()
    try:
        if args.action == "serve":
            from .server import serve

            serve(args.port, args.root)
        elif args.action == "generate":
            generate(args.database, args.orders, args.seed, args.skew)
            print(args.database)
        elif args.action == "compare":
            base, current = load(args.baseline), load(args.current)
            changes = regressions(base, current, args.threshold)
            differences = [
                k
                for k in ("os", "cpu", "threads", "python", "sqlite")
                if base["meta"].get(k) != current["meta"].get(k)
            ]
            if {tuple(t["indexes"]) for t in base["trials"]} != {
                tuple(t["indexes"]) for t in current["trials"]
            }:
                differences.append("trial sets (comparing shared configurations only)")
            if differences:
                message = "Differences in " + ", ".join(differences)
                if args.strict:
                    raise ValueError(message)
                print(message, file=sys.stderr)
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
                    workload_path=args.workload,
                    rounds=args.verification_rounds,
                    max_rows=args.max_rows,
                    max_frequency=args.max_frequency,
                    model_registry=args.model_registry,
                    strategy=args.strategy,
                )
                for p, r in data["verification"].items():
                    if args.strategy != "ml_assisted" and p in data.get("predictive", {}):
                        check = data["predictive"][p]["verification"]
                        print(p, "predictive", check["status"], check["indexes"])
                    print(p, r["status"], r["indexes"])
                    if r["ci95_low_pct"] is not None:
                        stats = r["candidate_ns"]
                        print(
                            f"  Follow-up cycle ms: median {stats['median'] / 1e6:.3f}, p95 {stats['p95'] / 1e6:.3f}, SD {stats['stdev'] / 1e6:.3f}"
                        )
                        print(
                            f"  95% bootstrap CI for improvement: {r['ci95_low_pct']:.2f}% to {r['ci95_high_pct']:.2f}%"
                        )
                    else:
                        print("  95% bootstrap CI unavailable (no proposed change)")
            else:
                render(args.output)
            print(args.output / "index.html")
    except (ValueError, OSError, sqlite3.Error, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
