"""Compatibility alias to standalone ``pytmva.optiondump``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pytmva.optiondump import (
    DL_OPTIONS as DL_OPTIONS,
)
from pytmva.optiondump import (
    print_parsed as print_parsed,
)

from . import Factory as _wired  # noqa: F401 - wires pytmva hooks

__all__ = ["DL_OPTIONS", "print_parsed"]

_sys.modules[__name__] = _importlib.import_module("pytmva.optiondump")
