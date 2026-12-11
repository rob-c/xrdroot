"""Compatibility alias to standalone ``pymultiplot.api``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.api import (
    draw_picture as draw_picture,
)
from pymultiplot.api import (
    plot as plot,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["draw_picture", "plot"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.api")
