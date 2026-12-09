"""Compatibility shim backed by standalone ``pyroofit.workspace``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.workspace import RooWorkspace

__all__ = [
    "RooWorkspace",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.workspace")
