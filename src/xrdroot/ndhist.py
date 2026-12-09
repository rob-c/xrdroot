"""N-dimensional dense histograms backed by standalone ``pyhist.ndhist``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.ndhist import (
    DENSE,
    DTYPES,
    DenseHistogram,
    NDHistogram,
    Part,
    Projected,
    booked_axis,
    caster,
    find_bin,
    first_last,
    low_edge,
    up_edge,
)

__all__ = [
    "DENSE",
    "DTYPES",
    "DenseHistogram",
    "NDHistogram",
    "Part",
    "Projected",
    "booked_axis",
    "caster",
    "find_bin",
    "first_last",
    "low_edge",
    "up_edge",
]

_sys.modules[__name__] = _importlib.import_module("pyhist.ndhist")
