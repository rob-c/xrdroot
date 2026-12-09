"""Compatibility shim backed by standalone ``pyroofit.roostats.bayesian``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.bayesian import BayesianCalculator

__all__ = [
    "BayesianCalculator",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.bayesian")
