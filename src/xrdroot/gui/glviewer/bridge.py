"""Compatibility alias to standalone ``pydatabrowse.gl.bridge``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pydatabrowse.gl.bridge import (
    PREFIX as PREFIX,
)
from pydatabrowse.gl.bridge import (
    page_class as page_class,
)
from pydatabrowse.gl.bridge import (
    parsed as parsed,
)
from pydatabrowse.gl.bridge import (
    wait_until as wait_until,
)

from . import GLView as _wired  # noqa: F401 - wires pydatabrowse.gl hooks

__all__ = ["PREFIX", "page_class", "parsed", "wait_until"]

_sys.modules[__name__] = _importlib.import_module("pydatabrowse.gl.bridge")
