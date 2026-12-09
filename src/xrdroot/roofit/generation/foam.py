"""Compatibility shim backed by standalone ``pyroofit.generation.foam``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.foam import (
    ROOFIT_CELLS,
    Foam,
    FoamGenerator,
)

__all__ = [
    "Foam",
    "FoamGenerator",
    "ROOFIT_CELLS",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.foam")
