"""Compatibility shim backed by standalone ``pyroofit.editing``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.editing import rename_all

__all__ = [
    "rename_all",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.editing")
