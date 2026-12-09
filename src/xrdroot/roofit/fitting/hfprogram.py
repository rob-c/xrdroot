"""Compatibility shim backed by standalone ``pyroofit.fitting.hfprogram``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.fitting.hfprogram import (
    NotCompiled,
    Program,
)

__all__ = [
    "NotCompiled",
    "Program",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.fitting.hfprogram")
