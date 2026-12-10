"""Compatibility shim backed by standalone ``pydatabrowse.qt.header``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.header import (
    HEADER_HEIGHT,
    Header,
)

__all__ = [
    "HEADER_HEIGHT",
    "Header",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.header")
