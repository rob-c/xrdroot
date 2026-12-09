"""Compatibility shim backed by standalone ``pyroofit.pdfs.simultaneous``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.simultaneous import (
    RooSimultaneous,
    _Projection,
)

__all__ = [
    "RooSimultaneous",
    "_Projection",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.simultaneous")
