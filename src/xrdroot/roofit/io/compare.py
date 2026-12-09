"""Compatibility shim backed by standalone ``pyroofit.io.compare``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.compare import workspace

__all__ = [
    "workspace",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.compare")
