"""Compatibility shim backed by standalone ``pyroofit.pdfs.multivar``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.multivar import RooMultiVarGaussian

__all__ = [
    "RooMultiVarGaussian",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.multivar")
