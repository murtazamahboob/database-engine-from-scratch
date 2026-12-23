"""Benchmark: B+ tree vs oracle, buffer-pool capacities, crash recovery.

Run: python examples/benchmark.py   (or: dbeng benchmark)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dbengine.cli import cmd_benchmark  # noqa: E402


class _Args:
    pass


def main() -> None:
    raise SystemExit(cmd_benchmark(_Args()))


if __name__ == "__main__":
    main()
