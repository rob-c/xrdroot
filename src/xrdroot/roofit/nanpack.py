"""Compatibility shim backed by standalone ``pyroofit.nanpack``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.nanpack import (
    pack,
    tagged,
    unpack,
)

__all__ = [
    "pack",
    "tagged",
    "unpack",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.nanpack")
