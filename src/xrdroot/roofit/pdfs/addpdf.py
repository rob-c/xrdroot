"""Compatibility shim backed by standalone ``pyroofit.pdfs.addpdf``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.addpdf import (
    RooAddPdf,
    RooRecursiveFraction,
)

__all__ = [
    "RooAddPdf",
    "RooRecursiveFraction",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.addpdf")
