"""Compatibility shim backed by standalone ``pyroofit.pdfs.lagrangian.cache``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.lagrangian.cache import (
    Cache,
    samples_needed,
)

__all__ = [
    "Cache",
    "samples_needed",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.lagrangian.cache")
