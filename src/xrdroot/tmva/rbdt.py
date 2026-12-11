"""Compatibility alias to standalone ``pytmva.rbdt``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.rbdt import (
    RBDT as RBDT,
)
from pytmva.rbdt import (
    SaveXGBoost as SaveXGBoost,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["RBDT", "SaveXGBoost"]

_sys.modules[__name__] = _importlib.import_module("pytmva.rbdt")
