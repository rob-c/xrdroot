"""Compatibility shim backed by standalone ``pyroofit.fitting.minimizer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.minimizer import (
    RooMinimizer,
    _status,
    as_set,
    cov_quality,
    first_step,
)

__all__ = [
    "RooMinimizer",
    "_status",
    "as_set",
    "cov_quality",
    "first_step",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.minimizer")
