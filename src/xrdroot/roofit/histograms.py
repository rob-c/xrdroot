"""Compatibility shim backed by standalone ``pyroofit.histograms``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histograms import (
    data_histogram,
    function_histogram,
    set_wrapper,
)

__all__ = [
    "data_histogram",
    "function_histogram",
    "set_wrapper",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histograms")
