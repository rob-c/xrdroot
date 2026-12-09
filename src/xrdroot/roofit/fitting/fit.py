"""Compatibility shim backed by standalone ``pyroofit.fitting.fit``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.fit import (
    fit_to,
    nll_options,
)

__all__ = [
    "fit_to",
    "nll_options",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.fit")
