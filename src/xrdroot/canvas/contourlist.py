"""Compatibility alias to standalone ``pycanvas.contourlist``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.contourlist import (
    contour_curves as contour_curves,
)
from pycanvas.contourlist import (
    level_order as level_order,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["contour_curves", "level_order"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.contourlist")
