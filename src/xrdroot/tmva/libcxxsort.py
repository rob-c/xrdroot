"""Compatibility alias to standalone ``pytmva.libcxxsort``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.libcxxsort import (
    order as order,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["order"]

_sys.modules[__name__] = _importlib.import_module("pytmva.libcxxsort")
