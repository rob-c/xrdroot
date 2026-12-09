"""Compatibility shim backed by standalone ``pyroofit.roostats.inverter``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.inverter import HypoTestInverter

__all__ = [
    "HypoTestInverter",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.inverter")
