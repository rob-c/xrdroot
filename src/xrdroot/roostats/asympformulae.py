"""Compatibility shim backed by standalone ``pyroofit.roostats.asympformulae``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.asympformulae import (
    expected_p_values,
    p_values,
)

__all__ = [
    "expected_p_values",
    "p_values",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.asympformulae")
