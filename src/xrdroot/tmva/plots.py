"""Compatibility alias to standalone ``pytmva.plots``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.plots import (
    VariablePlots as VariablePlots,
)
from pytmva.plots import (
    plot_variables as plot_variables,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["VariablePlots", "plot_variables"]

_sys.modules[__name__] = _importlib.import_module("pytmva.plots")
