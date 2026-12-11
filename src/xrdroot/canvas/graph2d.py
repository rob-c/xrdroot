"""Compatibility alias to standalone ``pycanvas.graph2d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.graph2d import (
    paint_graph2d as paint_graph2d,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["paint_graph2d"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.graph2d")
