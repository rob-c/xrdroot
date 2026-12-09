"""Compatibility shim backed by standalone ``pyroofit.cubature_batch``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.cubature_batch import adaptive_integrals

__all__ = [
    "adaptive_integrals",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.cubature_batch")
