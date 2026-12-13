"""Compatibility shim backed by standalone ``pyroofit.pdfs.linear``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.linear import (
    RooLinearCombination,
)

__all__ = [
    "RooLinearCombination",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.linear")
