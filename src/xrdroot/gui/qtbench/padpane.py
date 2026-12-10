"""Compatibility shim backed by standalone ``pydatabrowse.qt.padpane``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.padpane import (
    NONE,
    SWITCHES,
    WELLS,
    PadPane,
)

__all__ = [
    "NONE",
    "PadPane",
    "SWITCHES",
    "WELLS",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.padpane")
