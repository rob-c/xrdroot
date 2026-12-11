"""Compatibility alias to standalone ``pytmva.trafoxml``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.trafoxml import (
    read_transformations as read_transformations,
)
from pytmva.trafoxml import (
    write_transformations as write_transformations,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["read_transformations", "write_transformations"]

_sys.modules[__name__] = _importlib.import_module("pytmva.trafoxml")
