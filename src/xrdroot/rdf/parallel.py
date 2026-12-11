"""Compatibility alias to standalone ``pyrdf.engine.parallel``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from . import RDataFrame as _wired  # noqa: F401 - wires pyrdf.engine hooks

_sys.modules[__name__] = _importlib.import_module("pyrdf.engine.parallel")
