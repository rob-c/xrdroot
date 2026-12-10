"""Compatibility shim backed by standalone ``pydatabrowse.qt.inspector``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.inspector import (
    CUT_HINT,
    CUT_PLACEHOLDER,
    CUTS_LEAST,
    CUTS_SHARE,
    CUTS_SLACK,
    DEBOUNCE,
    INSPECTOR_WIDTH,
    MIME,
    START_DISTANCE,
    Inspector,
    cursor_text,
)

__all__ = [
    "CUTS_LEAST",
    "CUTS_SHARE",
    "CUTS_SLACK",
    "CUT_HINT",
    "CUT_PLACEHOLDER",
    "DEBOUNCE",
    "INSPECTOR_WIDTH",
    "Inspector",
    "MIME",
    "START_DISTANCE",
    "cursor_text",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.inspector")
