"""Compatibility shim backed by standalone ``pydatabrowse.bench.explorer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.explorer import (
    LISTED,
    MAX_DEPTH,
    MAX_KEYS,
    MORE,
    Explorer,
    Item,
    open_root,
)

__all__ = [
    "LISTED",
    "MAX_DEPTH",
    "MAX_KEYS",
    "MORE",
    "Explorer",
    "Item",
    "open_root",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.explorer")
