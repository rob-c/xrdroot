"""Compatibility shim backed by standalone ``pydatabrowse.bench.charts``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.charts import (
    BINS,
    CHARTS,
    PROFILE_MINIMUM,
    SAMPLE,
    Chart,
    bins_of,
    charts_for,
    default_chart,
)

__all__ = [
    "BINS",
    "CHARTS",
    "Chart",
    "PROFILE_MINIMUM",
    "SAMPLE",
    "bins_of",
    "charts_for",
    "default_chart",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.charts")
