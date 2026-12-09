"""Compatibility shim backed by standalone ``pyroofit.partint``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.partint import (
    announce_parts,
    factorises,
    groups,
    product_integral,
)

__all__ = [
    "announce_parts",
    "factorises",
    "groups",
    "product_integral",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.partint")
