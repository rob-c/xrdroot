"""Compatibility shim backed by standalone ``pyroofit.pdfs.wrapper``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.wrapper import RooWrapperPdf

__all__ = [
    "RooWrapperPdf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.wrapper")
