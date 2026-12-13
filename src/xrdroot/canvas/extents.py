"""Compatibility alias to standalone ``pycanvas.extents``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.extents import (
    extent as extent,
)
from pycanvas.extents import (
    reach as reach,
)
from pycanvas.extents import (
    shown_bins as shown_bins,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["extent", "reach", "shown_bins"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.extents")
