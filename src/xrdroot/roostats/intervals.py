"""Compatibility shim backed by standalone ``pyroofit.roostats.intervals``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.intervals import (
    ConfInterval,
    Named,
    SimpleInterval,
    same_parameters,
)

__all__ = [
    "ConfInterval",
    "Named",
    "SimpleInterval",
    "same_parameters",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.intervals")
