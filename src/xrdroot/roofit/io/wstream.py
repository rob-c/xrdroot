"""Compatibility shim backed by standalone ``pyroofit.io.wstream``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.wstream import Writer

__all__ = [
    "Writer",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.wstream")
