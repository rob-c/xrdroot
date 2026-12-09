"""Compatibility shim backed by standalone ``pyroofit.derivative``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.derivative import (
    RooDerivative,
    make_derivative,
)

__all__ = [
    "RooDerivative",
    "make_derivative",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.derivative")
