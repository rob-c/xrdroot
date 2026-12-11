"""Compatibility alias to standalone ``pycanvas.dressing``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.dressing import (
    axis_of as axis_of,
)
from pycanvas.dressing import (
    draw_painted as draw_painted,
)
from pycanvas.dressing import (
    dress_axes as dress_axes,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["axis_of", "draw_painted", "dress_axes"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.dressing")
