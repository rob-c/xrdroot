"""Compatibility alias to standalone ``pycanvas.picture``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.picture import (
    ACROSS as ACROSS,
)
from pycanvas.picture import (
    BEST as BEST,
)
from pycanvas.picture import (
    DOWN as DOWN,
)
from pycanvas.picture import (
    DRAFT as DRAFT,
)
from pycanvas.picture import (
    FALLING as FALLING,
)
from pycanvas.picture import (
    GOOD as GOOD,
)
from pycanvas.picture import (
    POOR as POOR,
)
from pycanvas.picture import (
    RISING as RISING,
)
from pycanvas.picture import (
    Bevel as Bevel,
)
from pycanvas.picture import (
    Reduced as Reduced,
)
from pycanvas.picture import (
    bevelled as bevelled,
)
from pycanvas.picture import (
    colour_named as colour_named,
)
from pycanvas.picture import (
    cropped as cropped,
)
from pycanvas.picture import (
    draw_line as draw_line,
)
from pycanvas.picture import (
    draw_text as draw_text,
)
from pycanvas.picture import (
    fill_rectangle as fill_rectangle,
)
from pycanvas.picture import (
    gradient as gradient,
)
from pycanvas.picture import (
    laid_over as laid_over,
)
from pycanvas.picture import (
    mirrored as mirrored,
)
from pycanvas.picture import (
    read as read,
)
from pycanvas.picture import (
    recoloured as recoloured,
)
from pycanvas.picture import (
    reduced as reduced,
)
from pycanvas.picture import (
    scaled as scaled,
)
from pycanvas.picture import (
    tiled as tiled,
)
from pycanvas.picture import (
    turned as turned,
)
from pycanvas.picture import (
    way_named as way_named,
)
from pycanvas.picture import (
    write as write,
)
from pycanvas.picture import (
    xpm as xpm,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = [
    "ACROSS",
    "BEST",
    "Bevel",
    "DOWN",
    "DRAFT",
    "FALLING",
    "GOOD",
    "POOR",
    "RISING",
    "Reduced",
    "bevelled",
    "colour_named",
    "cropped",
    "draw_line",
    "draw_text",
    "fill_rectangle",
    "gradient",
    "laid_over",
    "mirrored",
    "read",
    "recoloured",
    "reduced",
    "scaled",
    "tiled",
    "turned",
    "way_named",
    "write",
    "xpm",
]

_sys.modules[__name__] = _importlib.import_module("pycanvas.picture")
