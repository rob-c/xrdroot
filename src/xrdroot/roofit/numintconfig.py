"""Compatibility shim backed by standalone ``pyroofit.numintconfig``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.numintconfig import RooNumIntConfig

__all__ = [
    "RooNumIntConfig",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.numintconfig")
