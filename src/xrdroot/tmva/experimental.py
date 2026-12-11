"""Compatibility alias to standalone ``pytmva.experimental``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.experimental import (
    Compute as Compute,
)
from pytmva.experimental import (
    RReader as RReader,
)
from pytmva.experimental import (
    RStandardScaler as RStandardScaler,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Compute", "RReader", "RStandardScaler"]

_sys.modules[__name__] = _importlib.import_module("pytmva.experimental")
