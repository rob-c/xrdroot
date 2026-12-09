"""Compatibility shim backed by standalone ``pyroofit.roostats.bayesfuncs``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.bayesfuncs import (
    CdfFunction,
    Functor,
    Likelihood,
    Posterior,
    PosteriorFunction,
)

__all__ = [
    "CdfFunction",
    "Functor",
    "Likelihood",
    "Posterior",
    "PosteriorFunction",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.bayesfuncs")
