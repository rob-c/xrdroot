"""Compatibility alias to standalone ``pycanvas.colors``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.colors import (
    Colors as Colors,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Colors"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.colors")
