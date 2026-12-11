"""Compatibility alias to standalone ``pycanvas.legobox``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.legobox import (
    paint_h3_boxes as paint_h3_boxes,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["paint_h3_boxes"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.legobox")
