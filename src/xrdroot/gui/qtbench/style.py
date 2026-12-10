"""Compatibility shim backed by standalone ``pydatabrowse.qt.style``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.style import (
    FUSION,
    QSS,
    ROLES,
    apply,
    palette,
    stylesheet,
    values,
)

__all__ = [
    "FUSION",
    "QSS",
    "ROLES",
    "apply",
    "palette",
    "stylesheet",
    "values",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.style")
