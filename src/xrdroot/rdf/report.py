"""Compatibility alias to standalone ``pyrdf.engine.report``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.report import (
    CutFlowReport as CutFlowReport,
)
from pyrdf.engine.report import (
    CutInfo as CutInfo,
)
from pyrdf.engine.report import (
    Display as Display,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["CutFlowReport", "CutInfo", "Display"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.report")
