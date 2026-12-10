"""Compatibility shim backed by standalone ``pydatabrowse.qt.welcome``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.welcome import (
    HAVE_NONE,
    RECENT_HEADING,
    STEPS,
    TITLE,
    Welcome,
)

__all__ = [
    "HAVE_NONE",
    "RECENT_HEADING",
    "STEPS",
    "TITLE",
    "Welcome",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.welcome")
