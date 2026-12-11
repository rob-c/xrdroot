"""Compatibility alias to standalone ``pytmva.foamcells``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.foamcells import (
    Cells as Cells,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Cells"]

_sys.modules[__name__] = _importlib.import_module("pytmva.foamcells")
