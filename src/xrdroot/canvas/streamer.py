"""Compatibility alias to standalone ``pycanvas.streamer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.streamer import (
    STREAMED as STREAMED,
)
from pycanvas.streamer import (
    read_canvas as read_canvas,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["STREAMED", "read_canvas"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.streamer")
