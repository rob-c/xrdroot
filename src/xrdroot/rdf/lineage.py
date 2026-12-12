"""Compatibility alias to standalone ``pyrdf.engine.lineage``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.lineage import (
    Box as Box,
)
from pyrdf.engine.lineage import (
    lineage_of as lineage_of,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Box", "lineage_of"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.lineage")
