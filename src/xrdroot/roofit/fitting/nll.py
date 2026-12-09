"""Compatibility shim backed by standalone ``pyroofit.fitting.nll``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.nll import (
    RooNLLVar,
    _log_terms,
    create_nll,
)

__all__ = [
    "RooNLLVar",
    "_log_terms",
    "create_nll",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.nll")
