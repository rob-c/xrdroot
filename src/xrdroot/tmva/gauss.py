"""Compatibility alias to standalone ``pytmva.gauss``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.gauss import (
    Gauss as Gauss,
)
from pytmva.gauss import (
    Uniform as Uniform,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Gauss", "Uniform"]

_sys.modules[__name__] = _importlib.import_module("pytmva.gauss")
