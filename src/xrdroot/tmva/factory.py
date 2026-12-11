"""Compatibility alias to standalone ``pytmva.factory``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.factory import (
    Booked as Booked,
)
from pytmva.factory import (
    Factory as Factory,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Booked", "Factory"]

_sys.modules[__name__] = _importlib.import_module("pytmva.factory")
