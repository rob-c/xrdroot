"""Compatibility shim backed by standalone ``pyroofit.plot.projections``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.projections import (
    View,
    sliced,
    view,
)

__all__ = [
    "View",
    "sliced",
    "view",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.projections")
