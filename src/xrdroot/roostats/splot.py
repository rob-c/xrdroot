"""Compatibility shim backed by standalone ``pyroofit.roostats.splot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.splot import (
    Bins,
    TSPlot,
)

__all__ = [
    "Bins",
    "TSPlot",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.splot")
