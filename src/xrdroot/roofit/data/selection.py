"""Compatibility shim backed by standalone ``pyroofit.data.selection``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.data.selection import (
    component_range,
    context_of,
    in_range,
    selected,
)

__all__ = [
    "component_range",
    "context_of",
    "in_range",
    "selected",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.data.selection")
