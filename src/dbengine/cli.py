"""Command-line interface: ``dbeng demo`` and ``dbeng benchmark``."""

from __future__ import annotations

import argparse
from pathlib import Path

from .report import run_benchmark, run_demo


def cmd_demo(_args: argparse.Namespace) -> int:
    text = run_demo()
    print(text, end="")
    out = Path("outputs")
    out.mkdir(exist_ok=True)
    (out / "demo_report.txt").write_text(text)
    return 0


def cmd_benchmark(_args: argparse.Namespace) -> int:
    text = run_benchmark()
    print(text, end="")
    out = Path("outputs")
    out.mkdir(exist_ok=True)
    (out / "benchmark_report.txt").write_text(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dbeng",
        description="Database engine from scratch: pages, B+ tree, WAL, transactions.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="run the deterministic crash-recovery demo")
    sub.add_parser("benchmark", help="run the oracle-checked benchmark")
    args = parser.parse_args(argv)
    if args.command == "demo":
        return cmd_demo(args)
    return cmd_benchmark(args)


if __name__ == "__main__":
    raise SystemExit(main())
