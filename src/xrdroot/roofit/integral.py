"""Compatibility shim backed by standalone ``pyroofit.integral``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.integral import (
    RooCdf,
    RooRealIntegral,
    make_cdf,
    make_integral,
)

__all__ = [
    "RooCdf",
    "RooRealIntegral",
    "make_cdf",
    "make_integral",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.integral")
