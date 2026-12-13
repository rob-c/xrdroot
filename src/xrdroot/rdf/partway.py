"""Compatibility alias to standalone ``pyrdf.engine.partway``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.partway import (
    Callback as Callback,
)
from pyrdf.engine.partway import (
    Watch as Watch,
)
from pyrdf.engine.partway import (
    on_partial_result as on_partial_result,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Callback", "Watch", "on_partial_result"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.partway")
