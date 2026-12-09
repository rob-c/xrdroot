"""Compatibility shim backed by standalone ``pyroofit.selection``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.selection import (
    active,
    selecting,
)

__all__ = [
    "active",
    "selecting",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.selection")
