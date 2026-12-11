"""Compatibility alias to standalone ``pycanvas.virtualx``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.virtualx import (
    IMPLEMENTATIONS as IMPLEMENTATIONS,
)
from pycanvas.virtualx import (
    BatchVirtualX as BatchVirtualX,
)
from pycanvas.virtualx import (
    QtVirtualX as QtVirtualX,
)
from pycanvas.virtualx import (
    TVirtualX as TVirtualX,
)
from pycanvas.virtualx import (
    gVirtualX as gVirtualX,
)
from pycanvas.virtualx import (
    set_virtual_x as set_virtual_x,
)
from pycanvas.virtualx import (
    virtual_x as virtual_x,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = [
    "BatchVirtualX",
    "IMPLEMENTATIONS",
    "QtVirtualX",
    "TVirtualX",
    "gVirtualX",
    "set_virtual_x",
    "virtual_x",
]

_sys.modules[__name__] = _importlib.import_module("pycanvas.virtualx")
