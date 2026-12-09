"""Compatibility shim backed by standalone ``pyroofit.fitting.profile``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.profile import (
    RooProfileLL,
    create_profile,
)

__all__ = [
    "RooProfileLL",
    "create_profile",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.profile")
