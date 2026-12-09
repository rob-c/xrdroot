"""Compatibility shim backed by standalone ``pyroofit.compiled``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.compiled import Compiled

__all__ = [
    "Compiled",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.compiled")
