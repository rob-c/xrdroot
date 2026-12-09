"""Compatibility shim backed by standalone ``pyroofit.roostats.inverterresult``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.inverterresult import HypoTestInverterResult

__all__ = [
    "HypoTestInverterResult",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.inverterresult")
