"""Compatibility alias to standalone ``pytmva.types``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.types import (
    METHOD_NAMES as METHOD_NAMES,
)
from pytmva.types import (
    Types as Types,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["METHOD_NAMES", "Types"]

_sys.modules[__name__] = _importlib.import_module("pytmva.types")
