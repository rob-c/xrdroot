"""Compatibility shim backed by standalone ``pyroofit.plot.frame``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.frame import (
    AXIS,
    Axis,
    RooPlot,
    make_frame,
    set_axis,
    set_drawer,
    set_style,
)

__all__ = [
    "AXIS",
    "Axis",
    "RooPlot",
    "make_frame",
    "set_axis",
    "set_drawer",
    "set_style",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.frame")
