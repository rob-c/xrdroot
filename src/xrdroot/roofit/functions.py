"""Compatibility shim backed by standalone ``pyroofit.functions``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.functions import (
    RooAddition,
    RooFormulaVar,
    RooPolyVar,
    RooProduct,
)

__all__ = [
    "RooAddition",
    "RooFormulaVar",
    "RooPolyVar",
    "RooProduct",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.functions")
