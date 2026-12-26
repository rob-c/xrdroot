"""Compatibility shim backed by standalone ``pyroofit.io.read``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.read import read_object

__all__ = [
    "read_object",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.read")
