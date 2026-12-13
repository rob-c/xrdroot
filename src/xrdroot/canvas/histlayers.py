"""Compatibility alias to standalone ``pycanvas.histlayers``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.histlayers import arranged as arranged

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["arranged"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.histlayers")
