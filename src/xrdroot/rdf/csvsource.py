"""Compatibility alias to standalone ``pyrdf.engine.csvsource``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.csvsource import (
    TYPES as TYPES,
)
from pyrdf.engine.csvsource import (
    CsvOptions as CsvOptions,
)
from pyrdf.engine.csvsource import (
    from_csv as from_csv,
)
from pyrdf.engine.csvsource import (
    split as split,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["CsvOptions", "TYPES", "from_csv", "split"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.csvsource")
