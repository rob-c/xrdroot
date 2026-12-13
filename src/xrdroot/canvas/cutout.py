"""Compatibility alias to standalone ``pycanvas.cutout``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.cutout import CutOut as CutOut

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["CutOut"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.cutout")
