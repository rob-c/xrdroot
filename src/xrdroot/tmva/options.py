"""Compatibility alias to standalone ``pytmva.options``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.options import (
    Options as Options,
)
from pytmva.options import (
    truth as truth,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Options", "truth"]

_sys.modules[__name__] = _importlib.import_module("pytmva.options")
