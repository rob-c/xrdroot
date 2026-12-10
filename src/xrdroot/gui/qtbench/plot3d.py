"""Compatibility shim backed by standalone ``pydatabrowse.qt.plot3d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.plot3d import (
    Frame,
    coarsened,
    frame_of,
    paint,
)

__all__ = [
    "Frame",
    "coarsened",
    "frame_of",
    "paint",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.plot3d")
