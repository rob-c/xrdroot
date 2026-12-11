"""Compatibility alias to standalone ``pytmva.methods.crossvalidation``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.crossvalidation import (
    MethodCrossValidation as MethodCrossValidation,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodCrossValidation"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.crossvalidation")
