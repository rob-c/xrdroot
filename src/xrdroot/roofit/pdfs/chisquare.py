"""Compatibility shim backed by standalone ``pyroofit.pdfs.chisquare``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.chisquare import (
    RooChiSquarePdf,
    RooNonCentralChiSquare,
    bessel_i,
)

__all__ = [
    "RooChiSquarePdf",
    "RooNonCentralChiSquare",
    "bessel_i",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.chisquare")
