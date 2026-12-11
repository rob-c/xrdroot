"""Compatibility alias to standalone ``pyrdf.engine.tabular``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.tabular import (
    REMOTE as REMOTE,
)
from pyrdf.engine.tabular import (
    Columns as Columns,
)
from pyrdf.engine.tabular import (
    fetch as fetch,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Columns", "REMOTE", "fetch"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.tabular")
