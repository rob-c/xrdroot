"""Compatibility shim backed by standalone ``pydatabrowse.qt.window``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.window import (
    APPLICATION,
    FOOTER_HEIGHT,
    ORGANISATION,
    RECENT_LIMIT,
    TAB_KEYS,
    BenchWindow,
    open_window,
)

__all__ = [
    "APPLICATION",
    "BenchWindow",
    "FOOTER_HEIGHT",
    "ORGANISATION",
    "RECENT_LIMIT",
    "TAB_KEYS",
    "open_window",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.window")
