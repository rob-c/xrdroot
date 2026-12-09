"""Histogram projections, profiles, and rebinning backed by standalone ``pyhist.reshaping``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.errors import use_error_types as _use_error_types
from pyhist.reshaping import (
    _rebuilt,
    profiled,
    projection,
    projection_profile,
    rebinned,
)

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["_rebuilt", "profiled", "projection", "projection_profile", "rebinned"]

_sys.modules[__name__] = _importlib.import_module("pyhist.reshaping")
