"""Compatibility alias to standalone ``pytmva.method``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.method import (
    CLASSIFICATION as CLASSIFICATION,
)
from pytmva.method import (
    MULTICLASS as MULTICLASS,
)
from pytmva.method import (
    REGRESSION as REGRESSION,
)
from pytmva.method import (
    Method as Method,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["CLASSIFICATION", "MULTICLASS", "Method", "REGRESSION"]

_sys.modules[__name__] = _importlib.import_module("pytmva.method")
