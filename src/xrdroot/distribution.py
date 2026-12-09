"""Histogram distribution helpers backed by standalone ``pyhist.distribution``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.distribution import cumulative, quantiles, smooth
from pyhist.errors import use_error_types as _use_error_types

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["cumulative", "quantiles", "smooth"]

_sys.modules[__name__] = _importlib.import_module("pyhist.distribution")
