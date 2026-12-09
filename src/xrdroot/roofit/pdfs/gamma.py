"""Compatibility shim backed by standalone ``pyroofit.pdfs.gamma``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.gamma import (
    RooGamma,
    gamma_dist,
)

__all__ = [
    "RooGamma",
    "gamma_dist",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.gamma")
