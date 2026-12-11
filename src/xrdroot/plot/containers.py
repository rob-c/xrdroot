"""Compatibility alias to standalone ``pymultiplot.containers``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.containers import (
    histograms as histograms,
)
from pymultiplot.containers import (
    multigraph as multigraph,
)
from pymultiplot.containers import (
    stack as stack,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["histograms", "multigraph", "stack"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.containers")
