"""Compatibility shim backed by standalone ``pyroofit.pdfs.fftgen``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.fftgen import (
    ConvolutionContext,
    SampledContext,
)

__all__ = [
    "ConvolutionContext",
    "SampledContext",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.fftgen")
