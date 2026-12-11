"""Compatibility alias to standalone ``pytmva.torchnet``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.torchnet import (
    available as available,
)
from pytmva.torchnet import (
    train_descent as train_descent,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["available", "train_descent"]

_sys.modules[__name__] = _importlib.import_module("pytmva.torchnet")
