"""Compatibility alias to standalone ``pytmva.methods.category``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.category import (
    MethodCategory as MethodCategory,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodCategory"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.category")
