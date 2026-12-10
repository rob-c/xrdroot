"""Compatibility shim backed by standalone ``pydatabrowse.qt.explorer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.explorer import (
    CARD_HINT,
    CARD_ROWS,
    COLUMNS,
    DEBOUNCE,
    HERE,
    KINDS,
    KNOT_DEBOUNCE,
    KNOT_ROWS,
    KNOTS,
    LABEL_PIXELS,
    MARKED,
    NARROW_COLUMNS,
    NO_TARGET,
    NO_TILES,
    NO_WINDOW,
    SIX_ROWS,
    THUMB,
    TILE,
    Comparison,
    Explorer,
    name_of,
    said_of,
    score_of,
    tipped,
)

__all__ = [
    "CARD_HINT",
    "CARD_ROWS",
    "COLUMNS",
    "Comparison",
    "DEBOUNCE",
    "Explorer",
    "HERE",
    "KINDS",
    "KNOTS",
    "KNOT_DEBOUNCE",
    "KNOT_ROWS",
    "LABEL_PIXELS",
    "MARKED",
    "NARROW_COLUMNS",
    "NO_TARGET",
    "NO_TILES",
    "NO_WINDOW",
    "SIX_ROWS",
    "THUMB",
    "TILE",
    "name_of",
    "said_of",
    "score_of",
    "tipped",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.explorer")
