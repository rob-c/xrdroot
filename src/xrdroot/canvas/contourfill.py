"""Compatibility alias to standalone ``pycanvas.contourfill``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.contourfill import paint_contour_areas as paint_contour_areas
from pycanvas.contourfill import paint_contour_bands as paint_contour_bands

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["paint_contour_areas", "paint_contour_bands"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.contourfill")
