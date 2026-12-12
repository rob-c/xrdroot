"""Compatibility shim backed by standalone ``pyroofit.io.wplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.wplot import frame

__all__ = [
    "frame",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.wplot")
