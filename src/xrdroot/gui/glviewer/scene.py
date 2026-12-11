"""Compatibility alias to standalone ``pydatabrowse.gl.scene``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.gl.scene import (
    CAMERAS as CAMERAS,
)
from pydatabrowse.gl.scene import (
    Piece as Piece,
)
from pydatabrowse.gl.scene import (
    camera_data as camera_data,
)
from pydatabrowse.gl.scene import (
    scene_data as scene_data,
)

from . import GLView as _wired  # noqa: F401 - wires pydatabrowse.gl hooks

__all__ = ["CAMERAS", "Piece", "camera_data", "scene_data"]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.gl.scene")
