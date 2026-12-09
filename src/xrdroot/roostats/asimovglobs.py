"""Compatibility shim backed by standalone ``pyroofit.roostats.asimovglobs``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.asimovglobs import set_global_observables

__all__ = [
    "set_global_observables",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.asimovglobs")
