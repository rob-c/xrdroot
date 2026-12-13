"""Compatibility alias to standalone ``pytmva.rulefitting``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.rulefitting import (
    Events as Events,
)
from pytmva.rulefitting import (
    GradientPath as GradientPath,
)
from pytmva.rulefitting import (
    Terms as Terms,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Events", "GradientPath", "Terms"]

_sys.modules[__name__] = _importlib.import_module("pytmva.rulefitting")
