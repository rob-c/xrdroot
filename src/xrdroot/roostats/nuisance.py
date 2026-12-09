"""Compatibility shim backed by standalone ``pyroofit.roostats.nuisance``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.nuisance import NuisanceParametersSampler

__all__ = [
    "NuisanceParametersSampler",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.nuisance")
