"""Compatibility shim backed by standalone ``pyroofit.roostats.toymc``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.toymc import ToyMCSampler

__all__ = [
    "ToyMCSampler",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.toymc")
