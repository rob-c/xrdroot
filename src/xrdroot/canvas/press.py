"""Compatibility alias to standalone ``pycanvas.press``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.press import (
    Press as Press,
)
from pycanvas.press import (
    quantise as quantise,
)
from pycanvas.press import (
    ramp as ramp,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Press", "quantise", "ramp"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.press")
