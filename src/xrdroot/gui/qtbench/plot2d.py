"""Compatibility shim backed by standalone ``pydatabrowse.qt.plot2d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.plot2d import (
    SEGMENTS,
    paint,
    segments,
)

__all__ = [
    "SEGMENTS",
    "paint",
    "segments",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.plot2d")
