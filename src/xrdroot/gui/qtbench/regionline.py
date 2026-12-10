"""Compatibility shim backed by standalone ``pydatabrowse.qt.regionline``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.regionline import (
    CUT_HINT,
    OFFERS,
    POLYGON_HINT,
    SCALES,
    RegionLine,
    follow,
    follow_shapes,
    rounded,
    sentence,
    wanted,
    wanted_shapes,
)

__all__ = [
    "CUT_HINT",
    "OFFERS",
    "POLYGON_HINT",
    "RegionLine",
    "SCALES",
    "follow",
    "follow_shapes",
    "rounded",
    "sentence",
    "wanted",
    "wanted_shapes",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.regionline")
