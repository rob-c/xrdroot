"""Compatibility alias to standalone ``pyfit.scatterplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfit.scatterplot import (
    ScatterPlot as ScatterPlot,
)

from . import function as _wired  # noqa: F401 - wires xrdroot error/RNG/formula hooks

__all__ = ["ScatterPlot"]

_sys.modules[__name__] = _importlib.import_module("pyfit.scatterplot")
