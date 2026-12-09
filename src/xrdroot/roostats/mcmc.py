"""Compatibility shim backed by standalone ``pyroofit.roostats.mcmc``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.mcmc import (
    MCMCCalculator,
    MCMCInterval,
    kShortest,
    kTailFraction,
)

__all__ = [
    "MCMCCalculator",
    "MCMCInterval",
    "kShortest",
    "kTailFraction",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.mcmc")
