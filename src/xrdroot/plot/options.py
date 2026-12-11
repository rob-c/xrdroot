"""Compatibility alias to standalone ``pymultiplot.options``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.options import (
    KINDS as KINDS,
)
from pymultiplot.options import (
    Chosen as Chosen,
)
from pymultiplot.options import (
    choose as choose,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["Chosen", "KINDS", "choose"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.options")
