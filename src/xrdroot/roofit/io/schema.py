"""Compatibility shim backed by standalone ``pyroofit.io.schema``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.schema import validate

__all__ = [
    "validate",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.schema")
