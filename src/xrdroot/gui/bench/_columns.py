"""Compatibility shim backed by standalone ``pydatabrowse.bench.columns``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.columns import (
    CELLS,
    KEEP,
    Columns,
    Grid,
    Kept,
    in_ranges,
)

__all__ = [
    "CELLS",
    "Columns",
    "Grid",
    "KEEP",
    "Kept",
    "in_ranges",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.columns")
