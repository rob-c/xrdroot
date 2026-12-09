"""Compatibility shim backed by standalone ``pyroofit.pdfs.generic``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.generic import RooGenericPdf

__all__ = [
    "RooGenericPdf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.generic")
