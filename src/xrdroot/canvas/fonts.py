"""Compatibility alias to standalone ``pycanvas.fonts``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.fonts import (
    TTF_FILES as TTF_FILES,
)
from pycanvas.fonts import (
    Extent as Extent,
)
from pycanvas.fonts import (
    add_ttf as add_ttf,
)
from pycanvas.fonts import (
    draw_em as draw_em,
)
from pycanvas.fonts import (
    extent as extent,
)
from pycanvas.fonts import (
    face as face,
)
from pycanvas.fonts import (
    measure_em as measure_em,
)
from pycanvas.fonts import (
    properties as properties,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = [
    "Extent",
    "TTF_FILES",
    "add_ttf",
    "draw_em",
    "extent",
    "face",
    "measure_em",
    "properties",
]

_sys.modules[__name__] = _importlib.import_module("pycanvas.fonts")
