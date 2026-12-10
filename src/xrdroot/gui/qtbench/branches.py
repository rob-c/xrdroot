"""Compatibility shim backed by standalone ``pydatabrowse.qt.branches``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.branches import (
    BRANCH_MIME,
    BRANCHES_WIDTH,
    DEPTH_ROLE,
    FILTER_PLACEHOLDER,
    HINT,
    INDENT,
    NARROW,
    ROW_HEIGHT,
    SHOWN_ROLE,
    Branches,
    Row,
    paint_spark,
)

__all__ = [
    "BRANCHES_WIDTH",
    "BRANCH_MIME",
    "Branches",
    "DEPTH_ROLE",
    "FILTER_PLACEHOLDER",
    "HINT",
    "INDENT",
    "NARROW",
    "ROW_HEIGHT",
    "Row",
    "SHOWN_ROLE",
    "paint_spark",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.branches")
