"""Compatibility alias to standalone ``pytmva.evalmodes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.evalmodes import (
    EvaluatingModes as EvaluatingModes,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["EvaluatingModes"]

_sys.modules[__name__] = _importlib.import_module("pytmva.evalmodes")
