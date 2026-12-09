"""Compatibility shim backed by standalone ``pyroofit.roostats.combined``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.combined import (
    CombinedCalculator,
    ProfileLikelihoodCalculator,
    minimize_nll,
)

__all__ = [
    "CombinedCalculator",
    "ProfileLikelihoodCalculator",
    "minimize_nll",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.combined")
