"""Compatibility shim backed by standalone ``pyroofit.roostats.inverterlimits``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.inverterlimits import (
    MAX_SIGMA,
    closest_point_index,
    find_interpolated_limit,
    graph_eval,
    graph_x,
    quantile,
    sorted_order,
)

__all__ = [
    "MAX_SIGMA",
    "closest_point_index",
    "find_interpolated_limit",
    "graph_eval",
    "graph_x",
    "quantile",
    "sorted_order",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.inverterlimits")
