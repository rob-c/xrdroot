"""Compatibility shim backed by standalone ``pyroofit.histfactory.combine``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.combine import (
    combined_model,
    configure_for_measurement,
)

__all__ = [
    "combined_model",
    "configure_for_measurement",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.combine")
