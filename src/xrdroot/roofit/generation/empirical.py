"""Compatibility shim backed by standalone ``pyroofit.generation.empirical``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.empirical import EmpiricalSampler

__all__ = [
    "EmpiricalSampler",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.empirical")
