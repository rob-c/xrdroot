"""Compatibility alias to standalone ``pycanvas.raster3d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.raster3d import (
    RasterScreen as RasterScreen,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["RasterScreen"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.raster3d")
