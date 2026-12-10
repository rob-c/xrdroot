"""Compatibility shim backed by standalone ``pydatabrowse.qt.plot1d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.plot1d import (
    paint,
    paint_curve,
    scaled_before,
)

__all__ = [
    "paint",
    "paint_curve",
    "scaled_before",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.plot1d")
