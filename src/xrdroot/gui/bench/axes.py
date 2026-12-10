"""Compatibility shim backed by standalone ``pydatabrowse.bench.axes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.axes import (
    Scale,
    label,
    log_ticks,
    nice_ticks,
    tick_step,
    y_range,
)

__all__ = [
    "Scale",
    "label",
    "log_ticks",
    "nice_ticks",
    "tick_step",
    "y_range",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.axes")
