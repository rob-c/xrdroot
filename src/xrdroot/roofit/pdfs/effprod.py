"""Compatibility shim backed by standalone ``pyroofit.pdfs.effprod``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.effprod import RooEffProd

__all__ = [
    "RooEffProd",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.effprod")
