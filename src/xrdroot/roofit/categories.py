"""Compatibility shim backed by standalone ``pyroofit.categories``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.categories import (
    RooAbsCategory,
    RooBinningCategory,
    RooCategory,
    RooMappedCategory,
    RooMultiCategory,
    RooSuperCategory,
    RooThresholdCategory,
    State,
)

__all__ = [
    "RooAbsCategory",
    "RooBinningCategory",
    "RooCategory",
    "RooMappedCategory",
    "RooMultiCategory",
    "RooSuperCategory",
    "RooThresholdCategory",
    "State",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.categories")
