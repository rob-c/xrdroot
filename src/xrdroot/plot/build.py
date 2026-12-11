"""Compatibility alias to standalone ``pymultiplot.build``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.build import (
    picture as picture,
)
from pymultiplot.build import (
    relabelled as relabelled,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["picture", "relabelled"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.build")
