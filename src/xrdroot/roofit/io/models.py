"""Compatibility shim backed by standalone ``pyroofit.io.models``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.models import SIMPLE

__all__ = [
    "SIMPLE",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.models")
