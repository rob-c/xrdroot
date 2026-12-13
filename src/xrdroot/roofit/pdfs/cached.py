"""Compatibility shim backed by standalone ``pyroofit.pdfs.cached``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.cached import (
    CacheHistogram,
    Caches,
    RooAbsCachedPdf,
    cache_binning,
    sums_over,
)

__all__ = [
    "CacheHistogram",
    "Caches",
    "RooAbsCachedPdf",
    "cache_binning",
    "sums_over",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.cached")
