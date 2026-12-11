"""Compatibility alias to standalone ``pycanvas.curly``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.curly import (
    CURLY as CURLY,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["CURLY"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.curly")
