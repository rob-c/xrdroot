"""Random histogram filling backed by standalone ``pyhist.fillrandom``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.errors import use_error_types as _use_error_types
from pyhist.fillrandom import (
    AXIS_RANGE,
    POISSON_PER_BIN,
    STANDARD,
    STANDARD_2D,
    STANDARD_RANGE,
    bin_edges,
    fill_random,
    first_last,
    from_parent,
    standard_function,
)

from . import hist as _hist  # noqa: F401 - installs random/function hooks
from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "AXIS_RANGE",
    "POISSON_PER_BIN",
    "STANDARD",
    "STANDARD_2D",
    "STANDARD_RANGE",
    "bin_edges",
    "fill_random",
    "first_last",
    "from_parent",
    "standard_function",
]

_sys.modules[__name__] = _importlib.import_module("pyhist.fillrandom")
