"""Compatibility alias to standalone ``pydatabrowse.gl.view``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.gl.view import (
    DEFAULTS as DEFAULTS,
)
from pydatabrowse.gl.view import (
    PICTURE_FORMATS as PICTURE_FORMATS,
)
from pydatabrowse.gl.view import (
    GLView as GLView,
)

from . import GLView as _wired  # noqa: F401 - wires pydatabrowse.gl hooks

__all__ = ["DEFAULTS", "GLView", "PICTURE_FORMATS"]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.gl.view")
