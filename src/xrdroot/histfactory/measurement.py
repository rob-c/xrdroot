"""Compatibility shim backed by standalone ``pyroofit.histfactory.measurement``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.measurement import Measurement

__all__ = [
    "Measurement",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.measurement")
