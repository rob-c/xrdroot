"""Compatibility shim backed by standalone ``pyroofit.polyfunc``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.polyfunc import RooPolyFunc

__all__ = [
    "RooPolyFunc",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.polyfunc")
