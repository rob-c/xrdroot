"""Compatibility alias to standalone ``pytmva.boosting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.boosting import (
    Forest as Forest,
)
from pytmva.boosting import (
    Settings as Settings,
)
from pytmva.boosting import (
    bagged as bagged,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Forest", "Settings", "bagged"]

_sys.modules[__name__] = _importlib.import_module("pytmva.boosting")
