"""Compatibility alias to standalone ``pycanvas.paletteaxis``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.paletteaxis import paint_scale as paint_scale

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["paint_scale"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.paletteaxis")
