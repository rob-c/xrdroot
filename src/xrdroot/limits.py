"""Compatibility alias to standalone ``pycanvas.limits``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.limits import (
    AUTO_SIDE as AUTO_SIDE,
)
from pycanvas.limits import DBL_MAX as DBL_MAX
from pycanvas.limits import (
    Limits as Limits,
)
from pycanvas.limits import (
    auto_p2_limits as auto_p2_limits,
)
from pycanvas.limits import (
    find_good_limits as find_good_limits,
)
from pycanvas.limits import good_axes as good_axes
from pycanvas.limits import (
    optimize as optimize,
)
from pycanvas.limits import (
    optimize_limits as optimize_limits,
)

__all__ = [
    "AUTO_SIDE",
    "Limits",
    "auto_p2_limits",
    "find_good_limits",
    "optimize",
    "optimize_limits",
]

_sys.modules[__name__] = _importlib.import_module("pycanvas.limits")
