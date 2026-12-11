"""Compatibility alias to standalone ``pycanvas.marks``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.marks import (
    draw_markers as draw_markers,
)
from pycanvas.marks import (
    marker_path as marker_path,
)
from pycanvas.marks import (
    marker_pixels as marker_pixels,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["draw_markers", "marker_path", "marker_pixels"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.marks")
