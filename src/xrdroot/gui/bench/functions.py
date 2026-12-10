"""Compatibility shim backed by standalone ``pydatabrowse.bench.functions``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.functions import (
    DEFAULT_STAND,
    FUNCTIONS,
    SPLINE,
    STANDS,
    Function,
    Stand,
    cpp_of,
    formula,
    offered,
    shape_of,
    stand_of,
    terms_of,
)

__all__ = [
    "DEFAULT_STAND",
    "FUNCTIONS",
    "Function",
    "SPLINE",
    "STANDS",
    "Stand",
    "cpp_of",
    "formula",
    "offered",
    "shape_of",
    "stand_of",
    "terms_of",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.functions")
