"""Compatibility shim backed by standalone ``pydatabrowse.qt.plot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.qt.plot import (
    CLICK_PIXELS,
    PlotWidget,
    bin_sentence,
    frame_box,
    merge_regions,
    parse_region,
    parse_region_named,
    regions_of,
    scales_for,
    thumbnail,
    x_range,
)

__all__ = [
    "CLICK_PIXELS",
    "PlotWidget",
    "bin_sentence",
    "frame_box",
    "merge_regions",
    "parse_region",
    "parse_region_named",
    "regions_of",
    "scales_for",
    "thumbnail",
    "x_range",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.qt.plot")
