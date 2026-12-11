"""Compatibility alias to standalone ``pycanvas.gradient``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.gradient import (
    Gradient as Gradient,
)
from pycanvas.gradient import (
    gradient_of as gradient_of,
)
from pycanvas.gradient import (
    shade as shade,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Gradient", "gradient_of", "shade"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.gradient")
