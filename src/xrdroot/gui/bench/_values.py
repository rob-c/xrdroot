"""Compatibility shim backed by standalone ``pydatabrowse.bench.values``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.bench.values import (
    SAMPLE_SEED,
    SPARKLINE_BINS,
    SPARKLINE_ENTRIES,
    occupied,
    read,
    robust,
    sampled,
    sparkline_counts,
    stats_rows,
)

__all__ = [
    "SAMPLE_SEED",
    "SPARKLINE_BINS",
    "SPARKLINE_ENTRIES",
    "occupied",
    "read",
    "robust",
    "sampled",
    "sparkline_counts",
    "stats_rows",
]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.bench.values")
