"""Compatibility alias to standalone ``pymultiplot.composite``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.composite import (
    compare as compare,
)
from pymultiplot.composite import (
    ratio as ratio,
)
from pymultiplot.composite import (
    stack as stack,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["compare", "ratio", "stack"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.composite")
