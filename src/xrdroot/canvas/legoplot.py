"""Compatibility alias to standalone ``pycanvas.legoplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.legoplot import (
    paint_three_d as paint_three_d,
)
from pycanvas.legoplot import (
    three_d_kind as three_d_kind,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["paint_three_d", "three_d_kind"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.legoplot")
