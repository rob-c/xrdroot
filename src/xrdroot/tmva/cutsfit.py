"""Compatibility alias to standalone ``pytmva.cutsfit``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.cutsfit import (
    CutTable as CutTable,
)
from pytmva.cutsfit import (
    Sample as Sample,
)
from pytmva.cutsfit import (
    draw_mc as draw_mc,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["CutTable", "Sample", "draw_mc"]

_sys.modules[__name__] = _importlib.import_module("pytmva.cutsfit")
