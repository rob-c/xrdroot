#!/usr/bin/env python3
"""Partition the test tree into balanced shards for parallel CI runners.

Sharding by file rather than by collected test node avoids importing the full
test tree on every shard just to discard most of it, while greedy longest-
processing-time packing keeps heavy suites spread evenly across runners.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

#: Minimum synthetic byte weight for files whose runtime dwarfs their source length.
_FLOOR_WEIGHTS: dict[str, int] = {
    "tests/test_maintainability.py": 400_000,
}

#: Prefix multipliers for test families that launch Qt, Dask, numba or long fits.
_PREFIX_MULTIPLIERS: tuple[tuple[str, int], ...] = (
    ("tests/test_gui_", 3),
    ("tests/test_pyroot_rootbrowser", 3),
    ("tests/test_treeview_", 2),
    ("tests/test_roofit_", 2),
    ("tests/test_roostats_", 2),
    ("tests/test_histfactory_", 2),
    ("tests/test_tmva_", 2),
    ("tests/test_pyroot_dask", 3),
    ("tests/test_pyroot_numba", 3),
)


def discover_test_files(root: Path, tests_dir: str = "tests") -> list[str]:
    """Return every pytest file under *tests_dir* as sorted POSIX paths."""
    base = (root / tests_dir).resolve()
    resolved_root = root.resolve()
    found = [
        path.resolve().relative_to(resolved_root).as_posix()
        for path in base.rglob("*.py")
        if path.name.startswith("test_") or path.name.endswith("_test.py")
    ]
    return sorted(found)


def _file_weight(root: Path, rel_path: str) -> int:
    size = (root / rel_path).stat().st_size
    for prefix, factor in _PREFIX_MULTIPLIERS:
        if rel_path.startswith(prefix):
            size *= factor
            break
    return max(size, _FLOOR_WEIGHTS.get(rel_path, 0))


def assign_shards(root: Path, files: Sequence[str], shards: int) -> list[list[str]]:
    """Distribute *files* across *shards* bins using greedy LPT packing."""
    if shards < 1:
        raise ValueError("shards must be at least 1")
    weighted = sorted(
        ((_file_weight(root, path), path) for path in files),
        key=lambda item: (-item[0], item[1]),
    )
    bins: list[list[str]] = [[] for _ in range(shards)]
    totals = [0] * shards
    for weight, path in weighted:
        target = min(range(shards), key=totals.__getitem__)
        bins[target].append(path)
        totals[target] += weight
    return [sorted(bucket) for bucket in bins]


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    result.add_argument("--tests-dir", default="tests")
    result.add_argument("--shards", type=int, required=True)
    result.add_argument("--index", type=int, required=True)
    return result


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if not 0 <= args.index < args.shards:
        raise SystemExit(f"index {args.index} out of range for {args.shards} shards")
    files = discover_test_files(args.root, args.tests_dir)
    buckets = assign_shards(args.root, files, args.shards)
    for rel_path in buckets[args.index]:
        print(rel_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
