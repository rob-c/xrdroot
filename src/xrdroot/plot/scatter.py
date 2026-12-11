"""Compatibility alias to standalone ``pymultiplot.scatter``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.scatter import (
    Scatter as Scatter,
)
from pymultiplot.scatter import (
    scatter_layers as scatter_layers,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["Scatter", "scatter_layers"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.scatter")
