"""Compatibility shim backed by standalone ``pyroofit.data.table``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.data.table import (
    Roo1DTable,
    table_of,
)

__all__ = [
    "Roo1DTable",
    "table_of",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.data.table")
