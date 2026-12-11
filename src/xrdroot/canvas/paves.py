"""Compatibility alias to standalone ``pycanvas.paves``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.paves import (
    PAVES as PAVES,
)
from pycanvas.paves import (
    draw_box as draw_box,
)
from pycanvas.paves import (
    pave_box as pave_box,
)
from pycanvas.paves import (
    text_width as text_width,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["PAVES", "draw_box", "pave_box", "text_width"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.paves")
