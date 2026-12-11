"""Compatibility alias to standalone ``pycanvas.lego``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.lego import (
    MovingScreen as MovingScreen,
)
from pycanvas.lego import (
    Segment as Segment,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["MovingScreen", "Segment"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.lego")
