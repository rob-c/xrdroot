"""Compatibility alias to standalone ``pytmva.methods.svm``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.svm import (
    MethodSVM as MethodSVM,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodSVM"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.svm")
