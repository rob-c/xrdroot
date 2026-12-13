"""Compatibility shim backed by standalone ``pyroofit.pdfs.realsum``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.realsum import (
    RooRealSumFunc,
    RooRealSumPdf,
)

__all__ = [
    "RooRealSumFunc",
    "RooRealSumPdf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.realsum")
