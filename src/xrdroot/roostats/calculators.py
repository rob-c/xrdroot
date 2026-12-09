"""Compatibility shim backed by standalone ``pyroofit.roostats.calculators``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.calculators import (
    FrequentistCalculator,
    HybridCalculator,
    HypoTestCalculatorGeneric,
)

__all__ = [
    "FrequentistCalculator",
    "HybridCalculator",
    "HypoTestCalculatorGeneric",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.calculators")
