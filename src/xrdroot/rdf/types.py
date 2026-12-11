"""Compatibility alias to standalone ``pyrdf.engine.types``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyrdf.engine.types import (
    Description as Description,
)
from pyrdf.engine.types import (
    cxx_type as cxx_type,
)
from pyrdf.engine.types import (
    describe as describe,
)

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

__all__ = ["Description", "cxx_type", "describe"]

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.types")
