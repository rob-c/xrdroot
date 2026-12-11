"""Compatibility alias to standalone ``pycanvas.palette``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.palette import CHANNEL_ORDER as CHANNEL_ORDER
from pycanvas.palette import (
    colorize as colorize,
)
from pycanvas.palette import (
    encode_png as encode_png,
)
from pycanvas.palette import (
    read_vector_image as read_vector_image,
)

__all__ = ["colorize", "encode_png", "read_vector_image"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.palette")
