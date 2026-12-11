"""Compatibility alias to standalone ``pydatabrowse.gl.script``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.gl.script import (
    PAGE as PAGE,
)
from pydatabrowse.gl.script import (
    SCRIPT as SCRIPT,
)

from . import GLView as _wired  # noqa: F401 - wires pydatabrowse.gl hooks

__all__ = ["PAGE", "SCRIPT"]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.gl.script")
