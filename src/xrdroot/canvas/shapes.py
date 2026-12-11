"""Compatibility alias to standalone ``pycanvas.shapes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.shapes import (
    SHAPES as SHAPES,
)
from pycanvas.shapes import (
    canvas_point as canvas_point,
)
from pycanvas.shapes import (
    write as write,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["SHAPES", "canvas_point", "write"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.shapes")
