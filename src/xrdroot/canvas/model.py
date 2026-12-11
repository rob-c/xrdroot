"""Compatibility alias to standalone ``pycanvas.model``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.model import GRAYSCALE as GRAYSCALE
from pycanvas.model import (
    PRIMITIVES as PRIMITIVES,
)
from pycanvas.model import (
    Canvas as Canvas,
)
from pycanvas.model import (
    Pad as Pad,
)
from pycanvas.model import (
    Primitive as Primitive,
)
from pycanvas.model import (
    lookup as lookup,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["Canvas", "PRIMITIVES", "Pad", "Primitive", "lookup"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.model")
