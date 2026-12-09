"""Compatibility shim backed by standalone ``pyroofit.fitting.kahan``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.kahan import (
    COMPILED_ABOVE,
    Kahan,
)

__all__ = [
    "COMPILED_ABOVE",
    "Kahan",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.kahan")
