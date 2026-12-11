"""Compatibility alias to standalone ``pycanvas.contour``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.contour import (
    contour_segments as contour_segments,
)
from pycanvas.contour import (
    paint_contour_lines as paint_contour_lines,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["contour_segments", "paint_contour_lines"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.contour")
