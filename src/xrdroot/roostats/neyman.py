"""Compatibility shim backed by standalone ``pyroofit.roostats.neyman``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.neyman import (
    FeldmanCousins,
    NeymanConstruction,
)

__all__ = [
    "FeldmanCousins",
    "NeymanConstruction",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.neyman")
