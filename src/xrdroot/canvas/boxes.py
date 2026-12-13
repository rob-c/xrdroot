"""Compatibility alias to standalone ``pycanvas.boxes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.boxes import PixelBoxes as PixelBoxes
from pycanvas.boxes import add_boxes as add_boxes

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["PixelBoxes", "add_boxes"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.boxes")
