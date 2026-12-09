"""Compatibility shim backed by standalone ``pyroofit.io.stream``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.io.stream import (
    CUSTOM,
    Reader,
    Streamed,
    base,
)

__all__ = [
    "CUSTOM",
    "Reader",
    "Streamed",
    "base",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.io.stream")
