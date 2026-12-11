"""Compatibility alias to standalone ``pytmva.methods.pders``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.pders import (
    MethodPDERS as MethodPDERS,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodPDERS"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.pders")
