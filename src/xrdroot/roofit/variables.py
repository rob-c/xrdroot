"""Compatibility shim backed by standalone ``pyroofit.variables``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.variables import (
    RooAbsRealLValue,
    RooConstVar,
    RooLinearVar,
    RooRealVar,
    RooStringVar,
    is_infinite,
)

__all__ = [
    "RooAbsRealLValue",
    "RooConstVar",
    "RooLinearVar",
    "RooRealVar",
    "RooStringVar",
    "is_infinite",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.variables")
