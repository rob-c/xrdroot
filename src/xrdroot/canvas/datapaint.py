"""Compatibility alias to standalone ``pycanvas.datapaint``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.datapaint import (
    PAINTED as PAINTED,
)
from pycanvas.datapaint import (
    pixels_of as pixels_of,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["PAINTED", "pixels_of"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.datapaint")
