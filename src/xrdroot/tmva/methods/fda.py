"""Compatibility alias to standalone ``pytmva.methods.fda``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.fda import (
    MethodFDA as MethodFDA,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodFDA"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.fda")
