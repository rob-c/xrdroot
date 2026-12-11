"""Compatibility alias to standalone ``pytmva.shuffle``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.shuffle import (
    RandomGenerator as RandomGenerator,
)
from pytmva.shuffle import (
    shuffle as shuffle,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["RandomGenerator", "shuffle"]

_sys.modules[__name__] = _importlib.import_module("pytmva.shuffle")
