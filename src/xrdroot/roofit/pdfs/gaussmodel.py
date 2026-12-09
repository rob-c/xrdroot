"""Compatibility shim backed by standalone ``pyroofit.pdfs.gaussmodel``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.gaussmodel import RooGaussModel

__all__ = [
    "RooGaussModel",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.gaussmodel")
