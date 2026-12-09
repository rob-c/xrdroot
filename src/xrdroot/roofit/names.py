"""Compatibility shim backed by standalone ``pyroofit.names``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.names import (
    CONSTANTS,
    ENUM_TYPES,
    named_constant,
)

__all__ = [
    "CONSTANTS",
    "ENUM_TYPES",
    "named_constant",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.names")
