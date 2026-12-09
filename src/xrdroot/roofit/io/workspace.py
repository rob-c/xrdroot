"""Compatibility shim backed by standalone ``pyroofit.io.workspace``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.workspace import read_workspace

__all__ = [
    "read_workspace",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.workspace")
