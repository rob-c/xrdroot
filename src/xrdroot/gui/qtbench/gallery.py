"""Compatibility shim backed by standalone ``pydatabrowse.qt.gallery``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.gallery import (
    CARD_HEIGHT,
    CARD_WIDTH,
    GALLERY_HEIGHT,
    Gallery,
)

__all__ = [
    "CARD_HEIGHT",
    "CARD_WIDTH",
    "GALLERY_HEIGHT",
    "Gallery",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.gallery")
