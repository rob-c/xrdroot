"""Compatibility alias to standalone ``pytmva.crossval``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.crossval import (
    CrossValidation as CrossValidation,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["CrossValidation"]

_sys.modules[__name__] = _importlib.import_module("pytmva.crossval")
