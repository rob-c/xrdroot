"""Compatibility alias to standalone ``pycanvas.view3d``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.view3d import (
    View3D as View3D,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["View3D"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.view3d")
