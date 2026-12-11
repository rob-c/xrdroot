"""Compatibility alias to standalone ``pydatabrowse.gl.window``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.gl.window import (
    GLWindow as GLWindow,
)
from pydatabrowse.gl.window import (
    fill_menu as fill_menu,
)

from . import GLView as _wired  # noqa: F401 - wires pydatabrowse.gl hooks

__all__ = ["GLWindow", "fill_menu"]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.gl.window")
