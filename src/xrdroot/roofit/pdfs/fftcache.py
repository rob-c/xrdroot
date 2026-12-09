"""Compatibility shim backed by standalone ``pyroofit.pdfs.fftcache``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.fftcache import (
    FFTCache,
    buffered,
    cache_binning,
    scan_layout,
    sums_over,
)

__all__ = [
    "FFTCache",
    "buffered",
    "cache_binning",
    "scan_layout",
    "sums_over",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.fftcache")
