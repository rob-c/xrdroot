"""UHI histogram slicing and locator helpers backed by standalone ``pyhist.slicing``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.errors import use_error_types as _use_error_types
from pyhist.slicing import Locator, loc, overflow, rebin, underflow

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["Locator", "loc", "overflow", "rebin", "underflow"]

_sys.modules[__name__] = _importlib.import_module("pyhist.slicing")
