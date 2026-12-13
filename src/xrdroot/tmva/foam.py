"""Compatibility alias to standalone ``pytmva.foam``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.foam import (
    SEED as SEED,
)
from pytmva.foam import (
    Density as Density,
)
from pytmva.foam import (
    Foam as Foam,
)
from pytmva.foam import (
    ranges as ranges,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["SEED", "Density", "Foam", "ranges"]

_sys.modules[__name__] = _importlib.import_module("pytmva.foam")
