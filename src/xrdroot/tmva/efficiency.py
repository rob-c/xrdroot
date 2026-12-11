"""Compatibility alias to standalone ``pytmva.efficiency``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.efficiency import (
    Efficiencies as Efficiencies,
)
from pytmva.efficiency import (
    Spline1 as Spline1,
)
from pytmva.efficiency import (
    root as root,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Efficiencies", "Spline1", "root"]

_sys.modules[__name__] = _importlib.import_module("pytmva.efficiency")
