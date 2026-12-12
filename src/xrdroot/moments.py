"""Histogram statistical moments and bin lookups backed by standalone ``pyhist.moments``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.moments import (
    central_moment,
    correlation,
    covariance,
    effective_entries,
    extreme,
    extreme_index,
    find_bin,
    integral,
    interpolate,
    interpolate_grid,
    mean,
    mean_error,
    statistics,
    std,
    std_error,
)

__all__ = [
    "central_moment",
    "correlation",
    "covariance",
    "effective_entries",
    "extreme",
    "extreme_index",
    "find_bin",
    "integral",
    "interpolate",
    "interpolate_grid",
    "mean",
    "mean_error",
    "statistics",
    "std",
    "std_error",
]

_sys.modules[__name__] = _importlib.import_module("pyhist.moments")
