"""Compatibility shim backed by standalone ``pyroofit.fitting.binned``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.binned import (
    binned_part,
    binned_terms,
)

__all__ = [
    "binned_part",
    "binned_terms",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.binned")
