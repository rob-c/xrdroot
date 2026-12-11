"""Compatibility alias to standalone ``pycanvas.gaxis``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.gaxis import (
    GAXIS as GAXIS,
)
from pycanvas.gaxis import (
    gaxis as gaxis,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["GAXIS", "gaxis"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.gaxis")
