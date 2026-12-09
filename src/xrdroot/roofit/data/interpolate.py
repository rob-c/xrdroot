"""Compatibility shim backed by standalone ``pyroofit.data.interpolate``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.data.interpolate import (
    Axis,
    clone_rows,
    neville,
    weights_interpolated,
)

__all__ = [
    "Axis",
    "clone_rows",
    "neville",
    "weights_interpolated",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.data.interpolate")
