"""Compatibility shim backed by standalone ``pyroofit.roostats.asimov``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.asimov import (
    GenerateAsimovData,
    SetPrintLevel,
)

__all__ = [
    "GenerateAsimovData",
    "SetPrintLevel",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.asimov")
