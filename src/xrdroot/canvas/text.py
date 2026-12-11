"""Compatibility alias to standalone ``pycanvas.text``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.text import (
    SYMBOLS as SYMBOLS,
)
from pycanvas.text import (
    glyphs as glyphs,
)
from pycanvas.text import (
    pixel_size as pixel_size,
)
from pycanvas.text import (
    symbol_text as symbol_text,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["SYMBOLS", "glyphs", "pixel_size", "symbol_text"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.text")
