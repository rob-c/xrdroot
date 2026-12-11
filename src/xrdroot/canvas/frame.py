"""Compatibility alias to standalone ``pycanvas.frame``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pycanvas.frame import NO_TITLE as NO_TITLE
from pycanvas.frame import (
    dress as dress,
)
from pycanvas.frame import (
    extent as extent,
)
from pycanvas.frame import (
    open_axes as open_axes,
)
from pycanvas.frame import (
    owner as owner,
)
from pycanvas.frame import (
    shown_bins as shown_bins,
)

from . import Canvas as _wired  # noqa: F401 - wires pycanvas error hooks

__all__ = ["dress", "extent", "open_axes", "owner", "shown_bins"]

_sys.modules[__name__] = _importlib.import_module("pycanvas.frame")
