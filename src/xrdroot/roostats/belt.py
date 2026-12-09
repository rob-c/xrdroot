"""Compatibility shim backed by standalone ``pyroofit.roostats.belt``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.belt import (
    AcceptanceRegion,
    ConfidenceBelt,
    PointSetInterval,
)

__all__ = [
    "AcceptanceRegion",
    "ConfidenceBelt",
    "PointSetInterval",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.belt")
