"""Compatibility shim backed by standalone ``pyroofit.pdfs.bdecays``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.pdfs.bdecays import (
    RooBCPEffDecay,
    RooBCPGenDecay,
    RooBDecay,
)

__all__ = [
    "RooBCPEffDecay",
    "RooBCPGenDecay",
    "RooBDecay",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.pdfs.bdecays")
