"""Compatibility alias to standalone ``pytmva.methods.knn``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.methods.knn import (
    MethodKNN as MethodKNN,
)
from pytmva.methods.knn import (
    scale_widths as scale_widths,
)

from .. import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["MethodKNN", "scale_widths"]

_sys.modules[__name__] = _importlib.import_module("pytmva.methods.knn")
