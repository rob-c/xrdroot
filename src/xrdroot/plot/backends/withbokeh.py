"""Compatibility alias to standalone ``pymultiplot.backends.withbokeh``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.backends.withbokeh import (
    joined as joined,
)
from pymultiplot.backends.withbokeh import (
    panels as panels,
)
from pymultiplot.backends.withbokeh import (
    render as render,
)

from .. import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = ["joined", "panels", "render"]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.backends.withbokeh")
