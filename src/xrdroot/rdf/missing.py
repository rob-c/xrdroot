"""Compatibility alias to standalone ``pyrdf.engine.missing``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.missing import (
    default_value_for as default_value_for,
)
from pyrdf.engine.missing import (
    filter_available as filter_available,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["default_value_for", "filter_available"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.missing")
