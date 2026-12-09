"""Compatibility shim backed by standalone ``pyroofit.roostats.sampling``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.sampling import SamplingDistribution

__all__ = [
    "SamplingDistribution",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.sampling")
