"""Compatibility alias to standalone ``pycanvas.paint``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.paint import (
    CanvasWarning as CanvasWarning,
)
from pycanvas.paint import (
    paint as paint,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["CanvasWarning", "paint"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.paint")
