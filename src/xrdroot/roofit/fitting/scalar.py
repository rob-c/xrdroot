"""Compatibility shim backed by standalone ``pyroofit.fitting.scalar``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.scalar import (
    _density,
    _gaussian_integral,
    _NotScalar,
    constraint_sum,
    one_entry,
)

__all__ = [
    "_NotScalar",
    "_density",
    "_gaussian_integral",
    "constraint_sum",
    "one_entry",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.scalar")
