"""Compatibility alias to standalone ``pycanvas.styles``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.styles import (
    DPI as DPI,
)
from pycanvas.styles import (
    DRAWING as DRAWING,
)
from pycanvas.styles import LINE_STYLES as LINE_STYLES
from pycanvas.styles import (
    align as align,
)
from pycanvas.styles import (
    dashes as dashes,
)
from pycanvas.styles import (
    fill as fill,
)
from pycanvas.styles import (
    font as font,
)
from pycanvas.styles import (
    inches as inches,
)
from pycanvas.styles import (
    marker as marker,
)
from pycanvas.styles import (
    marker_size as marker_size,
)
from pycanvas.styles import (
    points as points,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["DPI", "DRAWING", "align", "dashes", "fill", "font", "inches", "marker",
           "marker_size", "points"]  # fmt: skip

_sys.modules[__name__] = _importlib.import_module("pycanvas.styles")
