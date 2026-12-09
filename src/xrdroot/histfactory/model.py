"""Compatibility shim backed by standalone ``pyroofit.histfactory.model``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.model import (
    Data,
    Sample,
    _hf,
)

__all__ = [
    "Data",
    "Sample",
    "_hf",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.model")
