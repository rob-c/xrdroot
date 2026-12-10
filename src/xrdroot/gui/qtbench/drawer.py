"""Compatibility shim backed by standalone ``pydatabrowse.qt.drawer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.drawer import (
    DRAWER_HEIGHT,
    PAGE,
    TABS,
    UNSEEN,
    Drawer,
    MacroHighlighter,
    RowsModel,
)

__all__ = [
    "DRAWER_HEIGHT",
    "Drawer",
    "MacroHighlighter",
    "PAGE",
    "RowsModel",
    "TABS",
    "UNSEEN",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.drawer")
