"""Compatibility alias to standalone ``pycanvas.polargram``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.polargram import (
    circle as circle,
)
from pycanvas.polargram import (
    find_align as find_align,
)
from pycanvas.polargram import (
    find_text_angle as find_text_angle,
)
from pycanvas.polargram import (
    inside_runs as inside_runs,
)
from pycanvas.polargram import (
    number_label as number_label,
)
from pycanvas.polargram import (
    polar_range as polar_range,
)
from pycanvas.polargram import (
    radian_label as radian_label,
)
from pycanvas.polargram import (
    reduce_fraction as reduce_fraction,
)
from pycanvas.polargram import (
    to_unit_circle as to_unit_circle,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = [
    "circle",
    "find_align",
    "find_text_angle",
    "inside_runs",
    "number_label",
    "polar_range",
    "radian_label",
    "reduce_fraction",
    "to_unit_circle",
]

_sys.modules[__name__] = _importlib.import_module("pycanvas.polargram")
