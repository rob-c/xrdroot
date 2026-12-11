"""Compatibility alias to standalone ``pycanvas.scatterplot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.scatterplot import (
    colormap as colormap,
)
from pycanvas.scatterplot import (
    paint_scatterplot as paint_scatterplot,
)
from pycanvas.scatterplot import (
    shades as shades,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["colormap", "paint_scatterplot", "shades"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.scatterplot")
