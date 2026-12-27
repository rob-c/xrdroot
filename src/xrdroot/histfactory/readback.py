"""Compatibility shim backed by standalone ``pyroofit.histfactory.readback``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.readback import measurement_from

__all__ = [
    "measurement_from",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.readback")
