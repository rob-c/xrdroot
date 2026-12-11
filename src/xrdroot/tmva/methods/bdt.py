"""Compatibility alias to standalone ``pytmva.methods.bdt``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.bdt import (
    MethodBDT as MethodBDT,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodBDT"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.bdt")
