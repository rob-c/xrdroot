"""Compatibility alias to standalone ``pymultiplot.candleplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.candleplot import (
    candle_layers as candle_layers,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["candle_layers"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.candleplot")
