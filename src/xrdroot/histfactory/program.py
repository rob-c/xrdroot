"""Compatibility shim backed by standalone ``pyroofit.histfactory.program``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.histfactory.program import hist2workspace

__all__ = [
    "hist2workspace",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.histfactory.program")
