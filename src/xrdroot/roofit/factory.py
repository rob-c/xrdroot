"""Compatibility shim backed by standalone ``pyroofit.factory``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.factory import (
    Factory,
    split,
)

__all__ = [
    "Factory",
    "split",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.factory")
