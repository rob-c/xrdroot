"""Histogram bin arithmetic backed by standalone ``pyhist.arithmetic``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyhist.arithmetic import (
    add,
    copied,
    divide,
    multiply,
    put_statistics,
    reset_statistics,
    scale,
)
from pyhist.errors import use_error_types as _use_error_types

from .errors import FormatError, UnsupportedFeatureError

_use_error_types(FormatError, UnsupportedFeatureError)

__all__ = ["add", "copied", "divide", "multiply", "put_statistics", "reset_statistics", "scale"]

_sys.modules[__name__] = _importlib.import_module("pyhist.arithmetic")
