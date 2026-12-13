"""Compatibility alias to standalone ``pytmva.networks``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.networks import (
    ACTIVATIONS as ACTIVATIONS,
)
from pytmva.networks import (
    activate as activate,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["ACTIVATIONS", "activate"]

_sys.modules[__name__] = _importlib.import_module("pytmva.networks")
