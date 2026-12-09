"""Compatibility shim backed by standalone ``pyroofit.kronrod``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.kronrod import (
    integrate,
    rule,
)

__all__ = [
    "integrate",
    "rule",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.kronrod")
