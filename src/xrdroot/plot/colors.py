"""Compatibility alias to standalone ``pymultiplot.colors``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pymultiplot.colors import (
    _GRADIENTS as _GRADIENTS,
)
from pymultiplot.colors import (
    _NAMED as _NAMED,
)
from pymultiplot.colors import (
    _PALETTE_NUMBERS as _PALETTE_NUMBERS,
)
from pymultiplot.colors import (
    _STOPS as _STOPS,
)
from pymultiplot.colors import (
    COLORS as COLORS,
)
from pymultiplot.colors import (
    ECOLOR as ECOLOR,
)
from pymultiplot.colors import (
    PALETTES as PALETTES,
)
from pymultiplot.colors import (
    PETROFF as PETROFF,
)
from pymultiplot.colors import (
    UNKNOWN as UNKNOWN,
)
from pymultiplot.colors import (
    _between as _between,
)
from pymultiplot.colors import (
    _gradient as _gradient,
)
from pymultiplot.colors import (
    _hex as _hex,
)
from pymultiplot.colors import (
    _named as _named,
)
from pymultiplot.colors import (
    color as color,
)
from pymultiplot.colors import (
    colormap as colormap,
)
from pymultiplot.colors import (
    palette as palette,
)
from pymultiplot.colors import (
    palette_color as palette_color,
)
from pymultiplot.colors import (
    saved as saved,
)

from . import plot as _wired  # noqa: F401 - wires pymultiplot error hooks

__all__ = [
    "COLORS",
    "ECOLOR",
    "PALETTES",
    "PETROFF",
    "UNKNOWN",
    "color",
    "palette",
    "palette_color",
    "saved",
]

_sys.modules[__name__] = _importlib.import_module("pymultiplot.colors")
