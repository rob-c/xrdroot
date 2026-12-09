"""Compatibility shim backed by standalone ``pyroofit.roostats.inverterscan``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.inverterscan import (
    _log,
    run_limit,
)

__all__ = [
    "_log",
    "run_limit",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.inverterscan")
