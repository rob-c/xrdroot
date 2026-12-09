"""Compatibility shim backed by standalone ``pyroofit.registry``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.registry import (
    MODULES,
    classes,
    find,
)

__all__ = [
    "MODULES",
    "classes",
    "find",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.registry")
