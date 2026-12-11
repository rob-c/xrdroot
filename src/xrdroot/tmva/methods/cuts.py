"""Compatibility alias to standalone ``pytmva.methods.cuts``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.cuts import (
    MethodCuts as MethodCuts,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodCuts"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.cuts")
