"""Compatibility alias to standalone ``pycanvas.pie``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.pie import (
    PIE as PIE,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["PIE"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.pie")
