"""Compatibility alias to standalone ``pytmva.methods.pdefoam``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.pdefoam import (
    MethodPDEFoam as MethodPDEFoam,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodPDEFoam"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.pdefoam")
