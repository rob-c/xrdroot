"""Compatibility shim backed by standalone ``pyroofit.plot.ellipse``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.ellipse import RooEllipse

__all__ = [
    "RooEllipse",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.ellipse")
