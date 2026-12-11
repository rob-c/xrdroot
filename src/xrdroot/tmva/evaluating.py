"""Compatibility alias to standalone ``pytmva.evaluating``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.evaluating import (
    Evaluating as Evaluating,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["Evaluating"]

_sys.modules[__name__] = _importlib.import_module("pytmva.evaluating")
