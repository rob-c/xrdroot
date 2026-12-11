"""Compatibility alias to standalone ``pyrdf.engine.patchwork``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.patchwork import (
    Befriended as Befriended,
)
from pyrdf.engine.patchwork import Friend as Friend
from pyrdf.engine.patchwork import (
    Patched as Patched,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Befriended", "Patched"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.patchwork")
