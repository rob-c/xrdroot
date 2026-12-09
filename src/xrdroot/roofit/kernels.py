"""Compatibility shim backed by standalone ``pyroofit.kernels``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.kernels import (
    active,
    fast_exp,
    fast_log,
    likelihood,
    scalar,
)

__all__ = [
    "active",
    "fast_exp",
    "fast_log",
    "likelihood",
    "scalar",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.kernels")
