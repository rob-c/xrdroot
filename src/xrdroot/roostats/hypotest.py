"""Compatibility shim backed by standalone ``pyroofit.roostats.hypotest``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.hypotest import HypoTestResult

__all__ = [
    "HypoTestResult",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.hypotest")
