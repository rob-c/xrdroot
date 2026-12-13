"""Histogram and axis booking helpers backed by standalone ``pyhist.booking``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.booking import (
    AXIS_STYLE,
    ERROR_OPTIONS,
    FILL,
    LINE,
    MARKER,
    Binning,
    axis_members,
    binning,
    even_bin,
    histogram_members,
    profile_members,
    split_title,
)
from pyhist.errors import use_error_types as _use_error_types

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = [
    "AXIS_STYLE",
    "ERROR_OPTIONS",
    "FILL",
    "LINE",
    "MARKER",
    "Binning",
    "axis_members",
    "binning",
    "even_bin",
    "histogram_members",
    "profile_members",
    "split_title",
]

_sys.modules[__name__] = _importlib.import_module("pyhist.booking")
