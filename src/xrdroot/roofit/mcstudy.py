"""Compatibility shim backed by standalone ``pyroofit.mcstudy``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.mcstudy import RooMCStudy

__all__ = [
    "RooMCStudy",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.mcstudy")
