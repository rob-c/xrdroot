"""Compatibility shim backed by standalone ``pyroofit.histfactory.output``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.output import (
    write_measurement,
)

__all__ = [
    "write_measurement",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.output")
