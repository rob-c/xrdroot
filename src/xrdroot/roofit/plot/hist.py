"""Compatibility shim backed by standalone ``pyroofit.plot.hist``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.hist import (
    RooHist,
    poisson_interval,
)

__all__ = [
    "RooHist",
    "poisson_interval",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.hist")
