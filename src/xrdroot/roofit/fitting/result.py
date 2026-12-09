"""Compatibility shim backed by standalone ``pyroofit.fitting.result``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.result import (
    RooFitResult,
    _global_cc,
)

__all__ = [
    "RooFitResult",
    "_global_cc",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.result")
