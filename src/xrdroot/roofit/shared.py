"""Compatibility shim backed by standalone ``pyroofit.shared``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.shared import (
    NULL_IDENTITY,
    PROPERTIES,
    UUID_FIELDS,
    SharedBinnings,
)

__all__ = [
    "NULL_IDENTITY",
    "PROPERTIES",
    "SharedBinnings",
    "UUID_FIELDS",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.shared")
