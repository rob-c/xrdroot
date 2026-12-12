"""Compatibility shim backed by standalone ``pyroofit.pdfs.binsampling``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.binsampling import (
    RooBinSamplingPdf,
)

__all__ = [
    "RooBinSamplingPdf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.binsampling")
