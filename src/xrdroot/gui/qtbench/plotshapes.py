"""Compatibility shim backed by standalone ``pydatabrowse.qt.plotshapes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.plotshapes import (
    ShapeHit,
    ShapeLabel,
    bounds,
    hit,
    label_text,
    moved,
    outline,
    paint,
    parse_shape,
    parse_shape_named,
    pixels_of,
    shape_labels,
)

__all__ = [
    "ShapeHit",
    "ShapeLabel",
    "bounds",
    "hit",
    "label_text",
    "moved",
    "outline",
    "paint",
    "parse_shape",
    "parse_shape_named",
    "pixels_of",
    "shape_labels",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.plotshapes")
