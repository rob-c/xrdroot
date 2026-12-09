"""Compatibility shim backed by standalone ``pyroofit.histfactory.make``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.make import MakeModelAndMeasurementFast

__all__ = [
    "MakeModelAndMeasurementFast",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.make")
