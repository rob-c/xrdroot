"""Compatibility alias to standalone ``pytmva.variables``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.variables import (
    ClassInfo as ClassInfo,
)
from pytmva.variables import (
    VariableInfo as VariableInfo,
)
from pytmva.variables import (
    internal_name as internal_name,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["ClassInfo", "VariableInfo", "internal_name"]

_sys.modules[__name__] = _importlib.import_module("pytmva.variables")
