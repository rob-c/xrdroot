"""Compatibility shim backed by standalone ``pyroofit.customizer``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.customizer import (
    RooCustomizer,
    redirect,
)

__all__ = [
    "RooCustomizer",
    "redirect",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.customizer")
