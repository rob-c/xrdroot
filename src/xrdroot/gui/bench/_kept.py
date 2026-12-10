"""Compatibility shim backed by standalone ``pydatabrowse.bench.kept``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.kept import (
    BUDGET,
    BUDGET_ENV,
    SELECT,
    SLICE,
    Column,
    Held,
    Mask,
    Painting,
    Slices,
    Sweeping,
    default_budget,
    histogram,
    keepable,
)

__all__ = [
    "BUDGET",
    "BUDGET_ENV",
    "Column",
    "Held",
    "Mask",
    "Painting",
    "SELECT",
    "SLICE",
    "Slices",
    "Sweeping",
    "default_budget",
    "histogram",
    "keepable",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.kept")
