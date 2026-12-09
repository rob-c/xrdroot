"""Compatibility shim backed by standalone ``pyroofit.formula``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.formula import (
    RooFormula,
    translate,
)

__all__ = [
    "RooFormula",
    "translate",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.formula")
