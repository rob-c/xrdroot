"""Compatibility shim backed by standalone ``pyroofit.pdfs.resolution``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.resolution import (
    BASIS_CODES,
    GENERIC,
    RooResolutionModel,
    RooTruthModel,
    basis_sign,
    basis_type,
)

__all__ = [
    "BASIS_CODES",
    "GENERIC",
    "RooResolutionModel",
    "RooTruthModel",
    "basis_sign",
    "basis_type",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.resolution")
