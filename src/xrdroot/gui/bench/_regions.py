"""Compatibility shim backed by standalone ``pydatabrowse.bench.regions``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.regions import (
    Cut,
    added,
    between,
    cut_of,
    fitted,
    next_name,
    outside,
    renamed,
    without,
)

__all__ = [
    "Cut",
    "added",
    "between",
    "cut_of",
    "fitted",
    "next_name",
    "outside",
    "renamed",
    "without",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.regions")
