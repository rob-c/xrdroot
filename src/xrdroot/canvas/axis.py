"""Compatibility alias to standalone ``pycanvas.axis``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.axis import (
    Axis as Axis,
)
from pycanvas.axis import (
    Label as Label,
)
from pycanvas.axis import (
    Painted as Painted,
)
from pycanvas.axis import (
    paint_axis as paint_axis,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Axis", "Label", "Painted", "paint_axis"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.axis")
