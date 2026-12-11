"""Compatibility alias to standalone ``pyrdf.engine.functions``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.functions import (
    TABLE as TABLE,
)
from pyrdf.engine.functions import (
    Function as Function,
)
from pyrdf.engine.functions import (
    call as call,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Function", "TABLE", "call"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.functions")
