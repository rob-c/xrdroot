"""Compatibility shim backed by standalone ``pyroofit.pdfs.lagrangian.inputs``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.lagrangian.inputs import (
    Config,
    example_of,
    found_in,
    histograms_of,
    opened,
    parameters_of,
)

__all__ = [
    "Config",
    "example_of",
    "found_in",
    "histograms_of",
    "opened",
    "parameters_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.lagrangian.inputs")
