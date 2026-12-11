"""Compatibility alias to standalone ``pydatabrowse.gl.panel``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.gl.panel import (
    AXES_NAMES as AXES_NAMES,
)
from pydatabrowse.gl.panel import (
    CAMERA_NAMES as CAMERA_NAMES,
)
from pydatabrowse.gl.panel import (
    CLIP_NAMES as CLIP_NAMES,
)
from pydatabrowse.gl.panel import (
    STYLE_NAMES as STYLE_NAMES,
)
from pydatabrowse.gl.panel import (
    Panel as Panel,
)

from . import GLView as _wired  # noqa: F401 - wires pydatabrowse.gl hooks

__all__ = ["AXES_NAMES", "CAMERA_NAMES", "CLIP_NAMES", "Panel", "STYLE_NAMES"]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.gl.panel")
