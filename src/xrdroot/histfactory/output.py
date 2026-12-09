"""Compatibility shim backed by standalone ``pyroofit.histfactory.output``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.output import (
    not_written,
    write_measurement,
)

__all__ = [
    "not_written",
    "write_measurement",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.output")
