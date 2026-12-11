"""Compatibility alias to standalone ``pyrdf.engine.snapshot``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.snapshot import (
    MODES as MODES,
)
from pyrdf.engine.snapshot import (
    Snapshot as Snapshot,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["MODES", "Snapshot"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.snapshot")
