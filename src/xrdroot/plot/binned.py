"""Compatibility alias to standalone ``pymultiplot.binned``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.binned import (
    Binned as Binned,
)
from pymultiplot.binned import (
    binned_layers as binned_layers,
)
from pymultiplot.binned import (
    number as number,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["Binned", "binned_layers", "number"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.binned")
