"""Compatibility alias to standalone ``pycanvas.iso``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.iso import (
    iso_polygons as iso_polygons,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["iso_polygons"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.iso")
