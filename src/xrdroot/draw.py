"""Text histogram drawing helpers backed by standalone ``pyhist.draw``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.draw import EIGHTHS, SHADES, bar, missing_picture, shade
from pyhist.errors import use_error_types as _use_error_types

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["EIGHTHS", "SHADES", "bar", "missing_picture", "shade"]

_sys.modules[__name__] = _importlib.import_module("pyhist.draw")
