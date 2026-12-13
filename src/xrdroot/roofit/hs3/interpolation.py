"""Compatibility shim backed by standalone ``pyroofit.hs3.interpolation``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.interpolation import (
    EXPONENTIAL,
    FLEXIBLE,
    PIECEWISE,
    Interpolation,
    codes_of,
    described,
    modifier_code,
    read,
    readings,
)

__all__ = [
    "EXPONENTIAL",
    "FLEXIBLE",
    "Interpolation",
    "PIECEWISE",
    "codes_of",
    "described",
    "modifier_code",
    "read",
    "readings",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.interpolation")
