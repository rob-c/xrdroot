"""Compatibility shim backed by standalone ``pyroofit.pdfs.extend``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.extend import (
    RooExtendedBinding,
    RooExtendPdf,
)

__all__ = [
    "RooExtendPdf",
    "RooExtendedBinding",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.extend")
