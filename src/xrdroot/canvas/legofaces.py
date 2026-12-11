"""Compatibility alias to standalone ``pycanvas.legofaces``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.legofaces import (
    back_box as back_box,
)
from pycanvas.legofaces import (
    box_corners as box_corners,
)
from pycanvas.legofaces import (
    draw_face as draw_face,
)
from pycanvas.legofaces import (
    front_box as front_box,
)
from pycanvas.legofaces import (
    lego_cells as lego_cells,
)
from pycanvas.legofaces import (
    surface_cells as surface_cells,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["back_box", "box_corners", "draw_face", "front_box", "lego_cells", "surface_cells"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.legofaces")
