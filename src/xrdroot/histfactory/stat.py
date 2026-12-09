"""Compatibility shim backed by standalone ``pyroofit.histfactory.stat``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.stat import (
    absolute_uncertainty,
    gamma_constraints,
    hist_values,
    relative_uncertainty,
)

__all__ = [
    "absolute_uncertainty",
    "gamma_constraints",
    "hist_values",
    "relative_uncertainty",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.stat")
