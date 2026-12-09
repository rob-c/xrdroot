"""Compatibility shim backed by standalone ``pyroofit.copies``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.copies import (
    copies_of,
    state_of,
    within,
)

__all__ = [
    "copies_of",
    "state_of",
    "within",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.copies")
