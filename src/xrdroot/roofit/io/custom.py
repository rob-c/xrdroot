"""Compatibility shim backed by standalone ``pyroofit.io.custom``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.custom import install

__all__ = [
    "install",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.custom")
