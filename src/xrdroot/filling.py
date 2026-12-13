"""Vectorised histogram and profile filling backed by standalone ``pyhist.filling``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.filling import (
    ONE_NAMES,
    _one_names,
    add_to_cells,
    count_flow,
    fill_histogram,
    fill_profile,
    fill_profile_one,
    flow_counted,
    global_bins,
    one_bin,
    one_terms,
    one_values,
    running,
)

__all__ = [
    "ONE_NAMES",
    "_one_names",
    "add_to_cells",
    "count_flow",
    "fill_histogram",
    "fill_profile",
    "fill_profile_one",
    "flow_counted",
    "global_bins",
    "one_bin",
    "one_terms",
    "one_values",
    "running",
]

_sys.modules[__name__] = _importlib.import_module("pyhist.filling")
