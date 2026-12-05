"""Check internal boundaries while keeping xrdroot one installed Python project."""

from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[1]
    if __package__ in (None, ""):
        sys.path.insert(0, str(root))
    from tools.component_contract.model import prefer_tree_engines

    prefer_tree_engines(root)
    from tools.component_contract.cli import main as run

    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
