"""Compatibility shim backed by standalone ``pyroofit.integration``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.integration import (
    EPS,
    _edges,
    announce,
    improper,
    integral,
    integrate_1d,
    numeric_names,
    romberg,
)

__all__ = [
    "EPS",
    "_edges",
    "announce",
    "improper",
    "integral",
    "integrate_1d",
    "numeric_names",
    "romberg",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.integration")
