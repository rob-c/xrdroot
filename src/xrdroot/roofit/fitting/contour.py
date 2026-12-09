"""Compatibility shim backed by standalone ``pyroofit.fitting.contour``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.contour import (
    BLUE,
    contour,
    two_variable_frame,
)

__all__ = [
    "BLUE",
    "contour",
    "two_variable_frame",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.contour")
