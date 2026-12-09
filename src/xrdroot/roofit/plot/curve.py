"""Compatibility shim backed by standalone ``pyroofit.plot.curve``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.curve import (
    EXTENDED,
    NO_WINGS,
    STRAIGHT,
    RooCurve,
    sample,
)

__all__ = [
    "EXTENDED",
    "NO_WINGS",
    "RooCurve",
    "STRAIGHT",
    "sample",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.curve")
