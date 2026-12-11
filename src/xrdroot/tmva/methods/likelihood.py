"""Compatibility alias to standalone ``pytmva.methods.likelihood``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.likelihood import (
    MethodLikelihood as MethodLikelihood,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodLikelihood"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.likelihood")
