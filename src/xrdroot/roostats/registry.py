"""Compatibility shim backed by standalone ``pyroofit.roostats.registry``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.registry import (
    MODULES,
    members,
)

__all__ = [
    "MODULES",
    "members",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.registry")
