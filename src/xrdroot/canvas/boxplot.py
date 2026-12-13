"""Compatibility alias to standalone ``pycanvas.boxplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.boxplot import paint_box_plot as paint_box_plot

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["paint_box_plot"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.boxplot")
