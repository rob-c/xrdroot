"""Compatibility alias to standalone ``pycanvas.scene``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.scene import (
    Scene as Scene,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Scene"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.scene")
