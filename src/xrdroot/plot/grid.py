"""Compatibility alias to standalone ``pymultiplot.grid``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.grid import (
    Grid as Grid,
)
from pymultiplot.grid import (
    grid_layers as grid_layers,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["Grid", "grid_layers"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.grid")
