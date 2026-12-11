"""Compatibility alias to standalone ``pytmva.envelope``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.envelope import (
    Classification as Classification,
)
from pytmva.envelope import (
    ClassificationResult as ClassificationResult,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Classification", "ClassificationResult"]

_sys.modules[__name__] = _importlib.import_module("pytmva.envelope")
