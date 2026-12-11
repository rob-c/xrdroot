"""Compatibility alias to standalone ``pymultiplot.request``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.request import (
    Request as Request,
)
from pymultiplot.request import (
    styled as styled,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["Request", "styled"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.request")
