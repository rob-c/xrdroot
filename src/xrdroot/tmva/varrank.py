"""Compatibility alias to standalone ``pytmva.varrank``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.varrank import (
    correlation_ratio as correlation_ratio,
)
from pytmva.varrank import (
    regression_rankings as regression_rankings,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["correlation_ratio", "regression_rankings"]

_sys.modules[__name__] = _importlib.import_module("pytmva.varrank")
