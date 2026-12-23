"""Demo: transactions, a crash, and WAL recovery on a fictional catalog.

Run: python examples/demo.py   (or: dbeng demo)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dbengine.cli import cmd_demo  # noqa: E402


class _Args:
    pass


def main() -> None:
    raise SystemExit(cmd_demo(_Args()))


if __name__ == "__main__":
    main()
