"""Compatibility shim backed by standalone ``pyfitslite.tables``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyfitslite.tables import ARRAY, NUMBER, STRING, VECTOR, VECTOR_TYPES, Column, columns

__all__ = ["ARRAY", "NUMBER", "STRING", "VECTOR", "VECTOR_TYPES", "Column", "columns"]

_sys.modules[__name__] = _importlib.import_module("pyfitslite.tables")
