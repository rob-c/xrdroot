"""Compatibility alias to standalone ``pycanvas.colourlevels``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.colourlevels import CONTOURS as CONTOURS
from pycanvas.colourlevels import Cells as Cells
from pycanvas.colourlevels import Levels as Levels
from pycanvas.colourlevels import cells_of as cells_of
from pycanvas.colourlevels import extremes as extremes
from pycanvas.colourlevels import levels_of as levels_of
from pycanvas.colourlevels import log_ends as log_ends
from pycanvas.colourlevels import paint_cells as paint_cells
from pycanvas.colourlevels import shades as shades

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = [
    "CONTOURS",
    "Cells",
    "Levels",
    "cells_of",
    "extremes",
    "levels_of",
    "log_ends",
    "paint_cells",
    "shades",
]

_sys.modules[__name__] = _importlib.import_module("pycanvas.colourlevels")
