"""Compatibility alias to standalone ``pytmva.loader``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.loader import (
    DataLoader as DataLoader,
)
from pytmva.loader import (
    EventTree as EventTree,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["DataLoader", "EventTree"]

_sys.modules[__name__] = _importlib.import_module("pytmva.loader")
