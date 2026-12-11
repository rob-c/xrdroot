"""Compatibility alias to standalone ``pycanvas.geompaint``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.geompaint import (
    GEOMETRY as GEOMETRY,
)
from pycanvas.geompaint import (
    paint_geometry as paint_geometry,
)
from pycanvas.geompaint import (
    paint_polyline3d as paint_polyline3d,
)
from pycanvas.geompaint import (
    paint_polymarker3d as paint_polymarker3d,
)
from pycanvas.geompaint import (
    points_of as points_of,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["GEOMETRY", "paint_geometry", "paint_polyline3d", "paint_polymarker3d", "points_of"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.geompaint")
