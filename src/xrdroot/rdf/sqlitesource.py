"""Compatibility alias to standalone ``pyrdf.engine.sqlitesource``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.sqlitesource import (
    DECLARED as DECLARED,
)
from pyrdf.engine.sqlitesource import (
    from_sqlite as from_sqlite,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["DECLARED", "from_sqlite"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.sqlitesource")
