"""Compatibility shim backed by standalone ``pyroofit.hs3.shapes``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.hs3.shapes import (
    KEYS,
    SHAPES,
    by_keys,
    reference,
    references,
)

__all__ = [
    "KEYS",
    "SHAPES",
    "by_keys",
    "reference",
    "references",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.hs3.shapes")
