"""Compatibility alias to standalone ``pytmva.batches``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.batches import (
    RDataLoader as RDataLoader,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["RDataLoader"]

_sys.modules[__name__] = _importlib.import_module("pytmva.batches")
