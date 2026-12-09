"""Compatibility shim backed by standalone ``pyroofit.pdfs.prodpdf``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.prodpdf import RooProdPdf

__all__ = [
    "RooProdPdf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.prodpdf")
