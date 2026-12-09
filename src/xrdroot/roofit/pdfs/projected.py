"""Compatibility shim backed by standalone ``pyroofit.pdfs.projected``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.projected import (
    RooProjectedPdf,
    projection,
)

__all__ = [
    "RooProjectedPdf",
    "projection",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.projected")
