"""Compatibility shim backed by standalone ``pyroofit.pdfs.histpdf``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.histpdf import (
    SAMPLE_EPSILON,
    RooHistFunc,
    RooHistPdf,
)

__all__ = [
    "RooHistFunc",
    "RooHistPdf",
    "SAMPLE_EPSILON",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.histpdf")
