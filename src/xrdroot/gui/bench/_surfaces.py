"""Compatibility shim backed by standalone ``pydatabrowse.bench.surfaces``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.surfaces import (
    BUDGET,
    CONTOURS,
    HERE,
    OFFERED,
    OUTSIDE,
    PLANE,
    SIGMA_HEIGHTS,
    TILES,
    WIDER,
    Box,
    Shape,
    Tile,
    attempt,
    card,
    click_window,
    clicked,
    fitted_cells,
    formula,
    model_of,
    offered,
    projected,
    projections,
    shape_in,
    shape_of,
    size,
    stands_on_a_plane,
    summary,
    unfitted,
)

__all__ = [
    "BUDGET",
    "Box",
    "CONTOURS",
    "HERE",
    "OFFERED",
    "OUTSIDE",
    "PLANE",
    "SIGMA_HEIGHTS",
    "Shape",
    "TILES",
    "Tile",
    "WIDER",
    "attempt",
    "card",
    "click_window",
    "clicked",
    "fitted_cells",
    "formula",
    "model_of",
    "offered",
    "projected",
    "projections",
    "shape_in",
    "shape_of",
    "size",
    "stands_on_a_plane",
    "summary",
    "unfitted",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.surfaces")
