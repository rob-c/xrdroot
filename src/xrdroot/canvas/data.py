"""Compatibility alias to standalone ``pycanvas.data``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.data import (
    DATA as DATA,
)
from pycanvas.data import (
    function_surface as function_surface,
)
from pycanvas.data import (
    paint_data as paint_data,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["DATA", "function_surface", "paint_data"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.data")
