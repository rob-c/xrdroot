"""Compatibility shim backed by standalone ``pyroofit.plot.params``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.plot.params import (
    Pave,
    param_on,
    set_pave,
)

__all__ = [
    "Pave",
    "param_on",
    "set_pave",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.plot.params")
