"""Compatibility alias to standalone ``pycanvas.axisnames``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.axisnames import names_of as names_of

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["names_of"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.axisnames")
