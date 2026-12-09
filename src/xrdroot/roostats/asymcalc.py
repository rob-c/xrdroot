"""Compatibility shim backed by standalone ``pyroofit.roostats.asymcalc``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.asymcalc import (
    AsymptoticCalculator,
    _sigma,
)

__all__ = [
    "AsymptoticCalculator",
    "_sigma",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.asymcalc")
