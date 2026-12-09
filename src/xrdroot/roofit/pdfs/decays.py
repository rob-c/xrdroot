"""Compatibility shim backed by standalone ``pyroofit.pdfs.decays``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.decays import (
    RooBMixDecay,
    RooDecay,
    draw_time,
    value,
)

__all__ = [
    "RooBMixDecay",
    "RooDecay",
    "draw_time",
    "value",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.decays")
