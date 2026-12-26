"""Compatibility shim backed by standalone ``pyroofit.cerf``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.cerf import (
    eval_cerf,
    eval_cerf_approx,
    faddeeva,
    faddeeva_fast,
)

__all__ = [
    "eval_cerf",
    "eval_cerf_approx",
    "faddeeva",
    "faddeeva_fast",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.cerf")
