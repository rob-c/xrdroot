"""Compatibility shim backed by standalone ``pyroofit.pdfs.efficiency``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.efficiency import RooEfficiency

__all__ = [
    "RooEfficiency",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.efficiency")
