"""Compatibility alias to standalone ``pycanvas.image``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.image import (
    IMAGES as IMAGES,
)
from pycanvas.image import (
    paint_image as paint_image,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["IMAGES", "paint_image"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.image")
