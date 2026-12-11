"""Compatibility alias to standalone ``pycanvas.raster``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.raster import (
    PixelLine as PixelLine,
)
from pycanvas.raster import (
    polyline_pixels as polyline_pixels,
)
from pycanvas.raster import (
    segment_pixels as segment_pixels,
)
from pycanvas.raster import (
    thin_pixels as thin_pixels,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["PixelLine", "polyline_pixels", "segment_pixels", "thin_pixels"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.raster")
