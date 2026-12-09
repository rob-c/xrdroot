"""Compatibility shim backed by standalone ``pyroofit.rng``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.rng import (
    Generator,
    RooRandom,
    generator,
)

__all__ = [
    "Generator",
    "RooRandom",
    "generator",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.rng")
