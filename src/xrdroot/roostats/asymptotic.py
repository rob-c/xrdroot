"""Compatibility shim backed by standalone ``pyroofit.roostats.asymptotic``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.asymptotic import evaluate_nll

__all__ = [
    "evaluate_nll",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.asymptotic")
