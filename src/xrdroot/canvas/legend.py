"""Compatibility alias to standalone ``pycanvas.legend``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.legend import (
    LEGEND as LEGEND,
)
from pycanvas.legend import (
    legend as legend,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["LEGEND", "legend"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.legend")
