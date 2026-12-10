"""Compatibility shim backed by standalone ``pydatabrowse.bench.reading``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.reading import Reading

__all__ = [
    "Reading",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.reading")
