"""Compatibility alias to standalone ``pycanvas.options``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.options import (
    ERRORS as ERRORS,
)
from pycanvas.options import (
    axisless as axisless,
)
from pycanvas.options import (
    histogram_option as histogram_option,
)
from pycanvas.options import (
    strip_same as strip_same,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["ERRORS", "axisless", "histogram_option", "strip_same"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.options")
