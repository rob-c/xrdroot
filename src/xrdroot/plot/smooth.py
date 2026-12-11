"""Compatibility alias to standalone ``pymultiplot.smooth``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.smooth import (
    smoothed as smoothed,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["smoothed"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.smooth")
