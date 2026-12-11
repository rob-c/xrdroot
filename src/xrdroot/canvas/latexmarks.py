"""Compatibility alias to standalone ``pycanvas.latexmarks``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.latexmarks import (
    command as command,
)
from pycanvas.latexmarks import (
    draw_shape as draw_shape,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["command", "draw_shape"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.latexmarks")
