"""Compatibility alias to standalone ``pytmva.eigen``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.eigen import (
    inverse_square_root as inverse_square_root,
)
from pytmva.eigen import (
    symmetric as symmetric,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["inverse_square_root", "symmetric"]

_sys.modules[__name__] = _importlib.import_module("pytmva.eigen")
